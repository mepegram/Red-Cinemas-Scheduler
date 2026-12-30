from datetime import datetime, timedelta, timezone

from app.main import seed_database
from app.models import ChecklistCompletion, Position


def test_employee_can_load_and_update_only_assigned_checklist(client, db):
    seed_database(db)
    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    manager_headers = {
        "Authorization": f"Bearer {manager_login.json()['access_token']}"
    }
    usher = db.query(Position).filter(Position.name == "Ushers").one()
    employee_response = client.post(
        "/api/employees",
        headers=manager_headers,
        json={
            "first_name": "Taylor",
            "last_name": "Morgan",
            "position_ids": [usher.id],
        },
    )
    employee_id = employee_response.json()["id"]
    invitation = client.post(
        f"/api/employees/{employee_id}/invitations",
        headers=manager_headers,
    ).json()
    employee_login = client.post(
        "/api/auth/register",
        json={
            "invitation_code": invitation["code"],
            "username": "taylor",
            "password": "Employee123!",
        },
    )
    employee_headers = {
        "Authorization": f"Bearer {employee_login.json()['access_token']}"
    }

    response = client.get(
        "/api/checklists?service_date=2026-12-30",
        headers=employee_headers,
    )

    assert response.status_code == 200
    checklists = response.json()["checklists"]
    assert {(item["position_key"], item["checklist_type"]) for item in checklists} == {
        ("ushers", "opening"),
        ("ushers", "closing"),
    }
    lobby_task = next(
        task
        for task in checklists[0]["tasks"]
        if task["key"] == "lobby-rounds"
    )
    assert lobby_task["repeat_minutes"] == 20
    assert lobby_task["completed"] is False

    complete_response = client.put(
        "/api/checklists/ushers/opening/lobby-rounds",
        headers=employee_headers,
        json={"service_date": "2026-12-30", "completed": True},
    )
    assert complete_response.status_code == 200
    assert complete_response.json()["completed_at"] is not None

    team_response = client.get(
        "/api/checklists/team?service_date=2026-12-30",
        headers=manager_headers,
    )
    assert team_response.status_code == 200
    team_checklist = next(
        item
        for item in team_response.json()["checklists"]
        if item["employee_profile_id"] == employee_id
        and item["position_key"] == "ushers"
        and item["checklist_type"] == "opening"
    )
    team_task = next(
        task for task in team_checklist["tasks"] if task["key"] == "lobby-rounds"
    )
    assert team_checklist["employee_name"] == "Taylor Morgan"
    assert team_task["completed"] is True
    assert team_task["completed_at"] == complete_response.json()["completed_at"]
    assert client.get(
        "/api/checklists/team?service_date=2026-12-30",
        headers=employee_headers,
    ).status_code == 403

    updated = client.get(
        "/api/checklists?service_date=2026-12-30",
        headers=employee_headers,
    ).json()["checklists"][0]
    assert next(task for task in updated["tasks"] if task["key"] == "lobby-rounds")[
        "completed"
    ] is True

    completion = db.query(ChecklistCompletion).one()
    completion.completed_at = datetime.now(timezone.utc) - timedelta(minutes=21)
    db.commit()
    due_again = client.get(
        "/api/checklists?service_date=2026-12-30",
        headers=employee_headers,
    ).json()["checklists"][0]
    assert next(task for task in due_again["tasks"] if task["key"] == "lobby-rounds")[
        "completed"
    ] is False

    forbidden = client.put(
        "/api/checklists/concessions/opening/overhead-lights",
        headers=employee_headers,
        json={"service_date": "2026-12-30", "completed": True},
    )
    assert forbidden.status_code == 403
