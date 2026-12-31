from datetime import date, datetime, timedelta, timezone

from app.main import seed_database
from app.models import (
    ChecklistCompletion,
    Position,
    Schedule,
    ScheduleStatus,
    Shift,
)


# 2026-12-30 is open 1:00 PM to 8:30 PM in the seeded sample week.
SERVICE_DATE = "2026-12-30"


def _login(client, username, password):
    response = client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
    )
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _create_profile(client, headers, first_name, position):
    return client.post(
        "/api/employees",
        headers=headers,
        json={
            "first_name": first_name,
            "last_name": "Morgan",
            "position_ids": [position.id],
        },
    ).json()["id"]


def test_manager_checklist_follows_scheduled_shift(client, db):
    seed_database(db)
    headers = _login(client, "manager", "Manager123!")
    position = db.query(Position).filter(Position.name == "Manager").one()
    profile_id = _create_profile(client, headers, "Taylor", position)
    client.post(
        "/api/auth/me/manager-profile",
        headers=headers,
        json={"employee_profile_id": profile_id},
    )
    url = f"/api/checklists?service_date={SERVICE_DATE}"

    assert client.get(url, headers=headers).json()["shift_types"] == []

    schedule = Schedule(week_start=date(2026, 12, 27), status=ScheduleStatus.PUBLISHED)
    db.add(schedule)
    db.flush()
    shift = Shift(
        schedule_id=schedule.id,
        employee_profile_id=profile_id,
        position_id=position.id,
        starts_at=datetime(2026, 12, 30, 12, 30),
        ends_at=datetime(2026, 12, 30, 17, 0),
    )
    db.add(shift)
    db.commit()

    for start, end, expected in (
        ((12, 30), (17, 0), ["opening"]),
        ((16, 0), (21, 0), ["closing"]),
        ((12, 30), (21, 0), ["opening", "closing"]),
        ((15, 0), (17, 0), ["opening"]),
    ):
        shift.starts_at = datetime(2026, 12, 30, *start)
        shift.ends_at = datetime(2026, 12, 30, *end)
        db.commit()
        assert client.get(url, headers=headers).json()["shift_types"] == expected

    response = client.put(
        "/api/checklists/ushers/opening/lobby-rounds",
        headers=headers,
        json={"service_date": SERVICE_DATE, "completed": True},
    )
    assert response.status_code == 200

    team = client.get(
        f"/api/checklists/team?service_date={SERVICE_DATE}",
        headers=headers,
    ).json()["checklists"]
    assert {(item["position_key"], item["checklist_type"]) for item in team} == {
        ("concessions", "opening"),
        ("ushers", "opening"),
    }
    usher_list = next(item for item in team if item["position_key"] == "ushers")
    task = next(task for task in usher_list["tasks"] if task["key"] == "lobby-rounds")
    assert task["completed_at"] == response.json()["completed_at"]

    completion = db.query(ChecklistCompletion).one()
    completion.completed_at = datetime.now(timezone.utc) - timedelta(minutes=21)
    db.commit()
    lists = client.get(url, headers=headers).json()["checklists"]
    usher_list = next(
        item
        for item in lists
        if item["position_key"] == "ushers" and item["checklist_type"] == "opening"
    )
    task = next(task for task in usher_list["tasks"] if task["key"] == "lobby-rounds")
    assert task["completed"] is False


def test_staff_cannot_use_checklists(client, db):
    seed_database(db)
    headers = _login(client, "manager", "Manager123!")
    usher = db.query(Position).filter(Position.name == "Ushers").one()
    profile_id = _create_profile(client, headers, "Sam", usher)
    invitation = client.post(
        f"/api/employees/{profile_id}/invitations",
        headers=headers,
    ).json()
    registered = client.post(
        "/api/auth/register",
        json={
            "invitation_code": invitation["code"],
            "username": "sam",
            "password": "Employee123!",
        },
    ).json()
    staff = {"Authorization": f"Bearer {registered['access_token']}"}

    assert client.get("/api/checklists", headers=staff).status_code == 403
    assert client.get("/api/checklists/team", headers=staff).status_code == 403
    assert client.put(
        "/api/checklists/ushers/opening/lobby-rounds",
        headers=staff,
        json={"service_date": SERVICE_DATE, "completed": True},
    ).status_code == 403
