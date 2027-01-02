from datetime import date, datetime, time, timedelta

from app.main import seed_database
from app.models import (
    AvailabilityRule,
    EmployeeProfile,
    Position,
    Schedule,
    ScheduleStatus,
    Shift,
    User,
    UserRole,
)
from app.security import hash_password


def test_availability_fourth_change_waits_for_manager_and_can_be_replaced(client, db):
    seed_database(db)
    position = db.query(Position).filter(Position.name == "Ushers").one()
    employee = EmployeeProfile(first_name="Alex", last_name="Taylor", positions=[position])
    db.add(User(username="alex", password_hash=hash_password("Employee123!"), role=UserRole.EMPLOYEE, employee_profile=employee))
    db.commit()
    manager = client.post("/api/auth/login", json={"username": "manager", "password": "Manager123!"}).json()["access_token"]
    token = client.post("/api/auth/login", json={"username": "alex", "password": "Employee123!"}).json()["access_token"]
    manager_headers = {"Authorization": f"Bearer {manager}"}
    headers = {"Authorization": f"Bearer {token}"}

    def save(available_days):
        return client.put("/api/me/availability", headers=headers, json={"rules": [
            {"weekday": day, "available": day in available_days, "start_time": None, "end_time": None}
            for day in range(7)
        ]})

    assert not save({0}).json()["pending"]
    for days in ({0, 1}, {0, 1, 2}, {0, 1, 2, 3}):
        assert not save(days).json()["pending"]
    assert not save({0, 1, 2, 3}).json()["pending"]
    pending = save({4}).json()
    assert pending["pending"]
    assert [r["weekday"] for r in pending["rules"] if r["available"]] == [0, 1, 2, 3]
    assert save({5}).json()["pending"]
    assert client.get("/api/availability-requests", headers=headers).status_code == 403
    requests = client.get("/api/availability-requests", headers=manager_headers).json()
    assert len(requests) == 1
    assert [r["weekday"] for r in requests[0]["rules"] if r["available"]] == [5]
    assert client.patch(f"/api/availability-requests/{employee.id}", headers=manager_headers, json={"status": "approved", "request_id": requests[0]["id"], "version": requests[0]["version"] - 1}).status_code == 409
    assert client.patch(f"/api/availability-requests/{employee.id}", headers=manager_headers, json={"status": "approved", "request_id": requests[0]["id"], "version": requests[0]["version"]}).status_code == 204
    current = client.get("/api/me/availability", headers=headers).json()
    assert not current["pending"]
    assert [r["weekday"] for r in current["rules"] if r["available"]] == [5]
    assert save({6}).json()["pending"]
    request = client.get("/api/availability-requests", headers=manager_headers).json()[0]
    assert client.patch(f"/api/availability-requests/{employee.id}", headers=manager_headers, json={"status": "denied", "request_id": request["id"], "version": request["version"]}).status_code == 204
    assert [r["weekday"] for r in client.get("/api/me/availability", headers=headers).json()["rules"] if r["available"]] == [5]


def test_manager_can_copy_staff_position_to_other_employee_but_not_manager_position(client, db):
    seed_database(db)
    concessions = db.query(Position).filter(Position.name == "Concessions").one()
    usher = db.query(Position).filter(Position.name == "Ushers").one()
    manager_position = db.query(Position).filter(Position.name == "Manager").one()
    employee = EmployeeProfile(first_name="Alex", last_name="Taylor", positions=[usher])
    manager_employee = EmployeeProfile(first_name="Morgan", last_name="Manager", positions=[manager_position])
    db.add_all([employee, manager_employee])
    db.commit()
    token = client.post("/api/auth/login", json={"username": "manager", "password": "Manager123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    schedule = client.get("/api/schedules?week_start=2027-01-03", headers=headers).json()
    payload = {"employee_profile_id": employee.id, "position_id": concessions.id, "starts_at": "2027-01-04T13:00", "ends_at": "2027-01-04T21:00"}
    url = f"/api/schedules/{schedule['id']}/shifts"
    assert client.post(url, headers=headers, json=payload).status_code == 400
    created = client.post(url, headers=headers, json={**payload, "override_position": True})
    assert created.status_code == 201
    assert client.put(f"{url}/{created.json()['id']}", headers=headers, json={**payload, "ends_at": "2027-01-04T20:00"}).status_code == 200
    assert client.post(url, headers=headers, json={**payload, "position_id": manager_position.id, "override_position": True}).status_code == 400
    assert client.post(url, headers=headers, json={**payload, "employee_profile_id": manager_employee.id, "override_position": True}).status_code == 400


def test_manager_and_staff_schedules_publish_independently(client, db):
    seed_database(db)
    manager_position = db.query(Position).filter(Position.name == "Manager").one()
    staff_position = db.query(Position).filter(Position.name == "Ushers").one()
    manager_profile = EmployeeProfile(first_name="Morgan", last_name="Manager", positions=[manager_position])
    staff_profile = EmployeeProfile(first_name="Taylor", last_name="Staff", positions=[staff_position])
    db.add_all([
        User(username="morgan", password_hash=hash_password("Employee123!"), role=UserRole.EMPLOYEE, employee_profile=manager_profile),
        User(username="taylor", password_hash=hash_password("Employee123!"), role=UserRole.EMPLOYEE, employee_profile=staff_profile),
    ])
    db.commit()
    def headers(username, password="Employee123!"):
        token = client.post("/api/auth/login", json={"username": username, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}
    admin = headers("manager", "Manager123!")
    manager_headers = headers("morgan")
    staff_headers = headers("taylor")
    week = "2035-01-07"
    schedule = client.get(f"/api/schedules?week_start={week}", headers=admin).json()
    path = f"/api/schedules/{schedule['id']}"
    def add(employee_id, position_id, day):
        return client.post(f"{path}/shifts", headers=admin, json={
            "employee_profile_id": employee_id, "position_id": position_id,
            "starts_at": f"{day}T13:00", "ends_at": f"{day}T20:00",
        })
    manager_shift = add(manager_profile.id, manager_position.id, week).json()
    staff_shift = add(staff_profile.id, staff_position.id, week).json()
    result = client.post(f"{path}/publish?category=manager", headers=admin)
    assert result.status_code == 200
    assert result.json()["manager_published"] is True
    assert result.json()["staff_published"] is False
    assert len(client.get(f"/api/me/schedule?week_start={week}", headers=manager_headers).json()["shifts"]) == 1
    assert client.get(f"/api/me/schedule?week_start={week}", headers=staff_headers).json()["shifts"] == []
    assert client.delete(f"{path}/shifts/{manager_shift['id']}", headers=admin).status_code == 409
    assert add(staff_profile.id, staff_position.id, "2035-01-08").status_code == 201
    assert client.post(f"{path}/publish?category=staff", headers=admin).status_code == 200
    assert len(client.get(f"/api/me/schedule?week_start={week}", headers=staff_headers).json()["shifts"]) == 2
    assert client.delete(f"{path}/shifts/{staff_shift['id']}", headers=admin).status_code == 409
    assert client.post(f"{path}/unpublish?category=manager", headers=admin).status_code == 200
    assert client.get(f"/api/me/schedule?week_start={week}", headers=manager_headers).json()["shifts"] == []
    assert len(client.get(f"/api/me/schedule?week_start={week}", headers=staff_headers).json()["shifts"]) == 2
    assert client.delete(f"{path}/shifts/{manager_shift['id']}", headers=admin).status_code == 204
    assert client.delete(f"{path}/shifts/{staff_shift['id']}", headers=admin).status_code == 409


def test_manager_builds_publishes_schedule_and_employee_sees_coworkers(client, db):
    seed_database(db)
    position = db.query(Position).filter(Position.name == "Concessions").one()
    sam = EmployeeProfile(
        first_name="Sam",
        last_name="Rivera",
        positions=[position],
    )
    taylor = EmployeeProfile(
        first_name="Taylor",
        last_name="Morgan",
        positions=[position],
    )
    db.add_all([sam, taylor])
    db.flush()
    db.add_all([
        User(
            username="sam",
            email="sam@example.com",
            password_hash=hash_password("Employee123!"),
            role=UserRole.EMPLOYEE,
            employee_profile=sam,
        ),
        User(
            username="taylor",
            email="taylor@example.com",
            password_hash=hash_password("Employee123!"),
            role=UserRole.EMPLOYEE,
            employee_profile=taylor,
        ),
    ])
    db.commit()

    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    manager_headers = {"Authorization": f"Bearer {manager_login.json()['access_token']}"}
    sam_login = client.post(
        "/api/auth/login",
        json={"username": "sam", "password": "Employee123!"},
    )
    sam_headers = {"Authorization": f"Bearer {sam_login.json()['access_token']}"}

    employee_calendar = client.get(
        "/api/calendar?start_date=2026-01-04&end_date=2026-01-10",
        headers=sam_headers,
    )
    assert employee_calendar.status_code == 200
    assert employee_calendar.json()[0]["opens_at"].startswith("11:00")

    availability = [
        {
            "weekday": weekday,
            "available": weekday in (0, 2),
            "start_time": "10:00" if weekday == 0 else None,
            "end_time": "14:00" if weekday == 0 else None,
        }
        for weekday in range(7)
    ]
    availability_response = client.put(
        "/api/me/availability",
        headers=sam_headers,
        json={"rules": availability},
    )
    assert availability_response.status_code == 200
    assert availability_response.json()["configured"] is True

    week_start = "2026-01-04"
    schedule_response = client.get(
        f"/api/schedules?week_start={week_start}",
        headers=manager_headers,
    )
    assert schedule_response.status_code == 200
    schedule_id = schedule_response.json()["id"]
    assert client.get(
        f"/api/me/schedule?week_start={week_start}",
        headers=sam_headers,
    ).json()["shifts"] == []

    sam_shift = {
        "employee_profile_id": sam.id,
        "position_id": position.id,
        "starts_at": "2026-01-04T10:00",
        "ends_at": "2026-01-04T12:00",
    }
    first_shift = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json=sam_shift,
    )
    assert first_shift.status_code == 201

    coworker_shift = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json={
            **sam_shift,
            "employee_profile_id": taylor.id,
            "starts_at": "2026-01-04T11:00",
            "ends_at": "2026-01-04T13:00",
        },
    )
    assert coworker_shift.status_code == 201

    overlap = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json={
            **sam_shift,
            "starts_at": "2026-01-04T11:30",
            "ends_at": "2026-01-04T13:00",
        },
    )
    assert overlap.status_code == 409
    assert "overlapping" in overlap.json()["detail"]

    outside_availability = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json={
            **sam_shift,
            "starts_at": "2026-01-04T15:00",
            "ends_at": "2026-01-04T16:00",
        },
    )
    assert outside_availability.status_code == 409
    assert outside_availability.json()["detail"]["code"] == "availability_warning"

    override = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json={
            **sam_shift,
            "starts_at": "2026-01-04T15:00",
            "ends_at": "2026-01-04T16:00",
            "override_availability": True,
        },
    )
    assert override.status_code == 201
    assert override.json()["availability_warning"] is True

    open_availability_shift = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json={
            **sam_shift,
            "starts_at": "2026-01-06T20:00",
            "ends_at": "2026-01-06T21:00",
        },
    )
    assert open_availability_shift.status_code == 201
    assert open_availability_shift.json()["availability_warning"] is False

    conflicting_time_off = client.post(
        "/api/time-off",
        headers=sam_headers,
        json={"start_date": week_start, "end_date": week_start},
    )
    review_conflicting = client.patch(
        f"/api/time-off/{conflicting_time_off.json()['id']}",
        headers=manager_headers,
        json={"status": "approved"},
    )
    assert review_conflicting.status_code == 409

    approved_time_off = client.post(
        "/api/time-off",
        headers=sam_headers,
        json={"start_date": "2026-01-05", "end_date": "2026-01-05"},
    )
    approved_review = client.patch(
        f"/api/time-off/{approved_time_off.json()['id']}",
        headers=manager_headers,
        json={"status": "approved"},
    )
    assert approved_review.status_code == 200
    blocked_shift = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json={
            **sam_shift,
            "starts_at": "2026-01-05T10:00",
            "ends_at": "2026-01-05T12:00",
            "override_availability": True,
        },
    )
    assert blocked_shift.status_code == 409
    assert "approved time off" in blocked_shift.json()["detail"]

    approved_url = f"/api/time-off/{approved_time_off.json()['id']}"
    assert client.delete(approved_url, headers=sam_headers).status_code == 409
    assert client.delete(approved_url, headers=manager_headers).status_code == 204
    assert client.delete(approved_url, headers=manager_headers).status_code == 404
    pending_url = f"/api/time-off/{conflicting_time_off.json()['id']}"
    assert client.delete(pending_url, headers=sam_headers).status_code == 204
    assert client.get("/api/time-off", headers=manager_headers).json() == []

    published = client.post(
        f"/api/schedules/{schedule_id}/publish",
        headers=manager_headers,
    )
    assert published.status_code == 200
    employee_schedule = client.get(
        f"/api/me/schedule?week_start={week_start}",
        headers=sam_headers,
    )
    assert employee_schedule.status_code == 200
    assert len(employee_schedule.json()["shifts"]) == 3
    assert employee_schedule.json()["shifts"][0]["coworkers"][0]["employee_name"] == "Taylor Morgan"


def test_employees_can_offer_and_swap_published_shifts_with_manager_approval(client, db):
    seed_database(db)
    position = db.query(Position).filter(Position.name == "Concessions").one()
    usher_position = db.query(Position).filter(Position.name == "Ushers").one()
    manager_position = db.query(Position).filter(Position.name == "Manager").one()
    sam = EmployeeProfile(first_name="Sam", last_name="Rivera", positions=[position])
    taylor = EmployeeProfile(first_name="Taylor", last_name="Morgan", positions=[usher_position])
    manager_employee = EmployeeProfile(
        first_name="Morgan",
        last_name="Manager",
        positions=[manager_position],
    )
    db.add_all([sam, taylor, manager_employee])
    db.flush()
    db.add_all([
        User(
            username="sam",
            email="sam@example.com",
            password_hash=hash_password("Employee123!"),
            role=UserRole.EMPLOYEE,
            employee_profile=sam,
        ),
        User(
            username="taylor",
            email="taylor@example.com",
            password_hash=hash_password("Employee123!"),
            role=UserRole.EMPLOYEE,
            employee_profile=taylor,
        ),
        User(
            username="manager-employee",
            email="manager-employee@example.com",
            password_hash=hash_password("ManagerEmployee123!"),
            role=UserRole.EMPLOYEE,
            employee_profile=manager_employee,
        ),
    ])
    today = date.today()
    days_until_sunday = (6 - today.weekday()) % 7
    first_week = today + timedelta(days=days_until_sunday + 7)
    offer_schedule = Schedule(week_start=first_week, status=ScheduleStatus.PUBLISHED)
    swap_schedule = Schedule(
        week_start=first_week + timedelta(days=7),
        status=ScheduleStatus.PUBLISHED,
    )
    db.add_all([offer_schedule, swap_schedule])
    db.flush()
    offer_shift = Shift(
        schedule=offer_schedule,
        employee=sam,
        position=position,
        starts_at=datetime.combine(first_week, time(10)),
        ends_at=datetime.combine(first_week, time(14)),
    )
    manager_shift = Shift(
        schedule=offer_schedule,
        employee=manager_employee,
        position=manager_position,
        starts_at=datetime.combine(first_week, time(15)),
        ends_at=datetime.combine(first_week, time(19)),
    )
    sam_swap_shift = Shift(
        schedule=swap_schedule,
        employee=sam,
        position=position,
        starts_at=datetime.combine(swap_schedule.week_start, time(10)),
        ends_at=datetime.combine(swap_schedule.week_start, time(14)),
    )
    taylor_swap_shift = Shift(
        schedule=swap_schedule,
        employee=taylor,
        position=usher_position,
        starts_at=datetime.combine(swap_schedule.week_start, time(15)),
        ends_at=datetime.combine(swap_schedule.week_start, time(19)),
    )
    db.add_all([offer_shift, manager_shift, sam_swap_shift, taylor_swap_shift])
    db.commit()

    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager-employee", "password": "ManagerEmployee123!"},
    )
    assert manager_login.json()["role"] == "MANAGER"
    manager_headers = {"Authorization": f"Bearer {manager_login.json()['access_token']}"}
    sam_login = client.post(
        "/api/auth/login",
        json={"username": "sam", "password": "Employee123!"},
    )
    sam_headers = {"Authorization": f"Bearer {sam_login.json()['access_token']}"}
    taylor_login = client.post(
        "/api/auth/login",
        json={"username": "taylor", "password": "Employee123!"},
    )
    taylor_headers = {"Authorization": f"Bearer {taylor_login.json()['access_token']}"}

    offered = client.post(
        "/api/me/shift-trades",
        headers=sam_headers,
        json={"shift_id": offer_shift.id, "kind": "offer"},
    )
    assert offered.status_code == 201

    manager_board = client.get("/api/me/shift-trades", headers=manager_headers)
    assert all(item["id"] != offered.json()["id"] for item in manager_board.json())
    manager_cannot_accept = client.patch(
        f"/api/me/shift-trades/{offered.json()['id']}/response",
        headers=manager_headers,
        json={"accepted": True},
    )
    assert manager_cannot_accept.status_code == 409

    manager_offer = client.post(
        "/api/me/shift-trades",
        headers=manager_headers,
        json={"shift_id": manager_shift.id, "kind": "offer"},
    )
    assert manager_offer.status_code == 201
    usher_cannot_accept = client.patch(
        f"/api/me/shift-trades/{manager_offer.json()['id']}/response",
        headers=taylor_headers,
        json={"accepted": True},
    )
    assert usher_cannot_accept.status_code == 409

    available_offer = client.get("/api/me/shift-trades", headers=taylor_headers)
    assert all(
        item["id"] != manager_offer.json()["id"]
        for item in available_offer.json()
    )
    offered_request = next(
        request for request in available_offer.json() if request["id"] == offered.json()["id"]
    )
    assert offered_request["can_respond"] is True
    accepted_offer = client.patch(
        f"/api/me/shift-trades/{offered.json()['id']}/response",
        headers=taylor_headers,
        json={"accepted": True},
    )
    assert accepted_offer.status_code == 200
    assert accepted_offer.json()["status"] == "pending_manager"
    availability = [{"weekday": day, "available": False} for day in range(7)]
    assert client.put("/api/me/availability", headers=taylor_headers, json={"rules": availability}).status_code == 200
    warning = client.patch(
        f"/api/shift-trades/{offered.json()['id']}",
        headers=manager_headers,
        json={"status": "approved"},
    )
    assert warning.status_code == 409
    assert warning.json()["detail"]["code"] == "availability_warning"
    db.refresh(offer_shift)
    assert offer_shift.employee_profile_id == sam.id
    approved_offer = client.patch(
        f"/api/shift-trades/{offered.json()['id']}",
        headers=manager_headers,
        json={"status": "approved", "override_availability": True},
    )
    assert approved_offer.status_code == 200
    db.refresh(offer_shift)
    assert offer_shift.employee_profile_id == taylor.id

    swap = client.post(
        "/api/me/shift-trades",
        headers=sam_headers,
        json={"shift_id": sam_swap_shift.id, "kind": "swap"},
    )
    assert swap.status_code == 201
    swap_options = client.get(
        f"/api/me/shift-trades/{swap.json()['id']}/swap-options",
        headers=taylor_headers,
    )
    assert [option["id"] for option in swap_options.json()] == [taylor_swap_shift.id]
    accepted_swap = client.patch(
        f"/api/me/shift-trades/{swap.json()['id']}/response",
        headers=taylor_headers,
        json={"accepted": True, "trade_shift_id": taylor_swap_shift.id},
    )
    assert accepted_swap.status_code == 200
    assert accepted_swap.json()["status"] == "pending_manager"
    swap_warning = client.patch(
        f"/api/shift-trades/{swap.json()['id']}",
        headers=manager_headers,
        json={"status": "approved"},
    )
    assert swap_warning.status_code == 409
    assert swap_warning.json()["detail"]["code"] == "availability_warning"
    db.refresh(sam_swap_shift)
    db.refresh(taylor_swap_shift)
    assert sam_swap_shift.employee_profile_id == sam.id
    assert taylor_swap_shift.employee_profile_id == taylor.id
    approved_swap = client.patch(
        f"/api/shift-trades/{swap.json()['id']}",
        headers=manager_headers,
        json={"status": "approved", "override_availability": True},
    )
    assert approved_swap.status_code == 200
    db.refresh(sam_swap_shift)
    db.refresh(taylor_swap_shift)
    assert sam_swap_shift.employee_profile_id == taylor.id
    assert taylor_swap_shift.employee_profile_id == sam.id


def test_manager_posts_open_shift_for_qualified_employees_to_request(client, db):
    seed_database(db)
    concessions = db.query(Position).filter(Position.name == "Concessions").one()
    manager_position = db.query(Position).filter(Position.name == "Manager").one()
    sam = EmployeeProfile(first_name="Sam", last_name="Rivera", positions=[concessions])
    taylor = EmployeeProfile(first_name="Taylor", last_name="Morgan", positions=[concessions])
    db.add_all([sam, taylor])
    db.flush()
    db.add_all([
        User(
            username="sam",
            email="sam@example.com",
            password_hash=hash_password("Employee123!"),
            role=UserRole.EMPLOYEE,
            employee_profile=sam,
        ),
        User(
            username="taylor",
            email="taylor@example.com",
            password_hash=hash_password("Employee123!"),
            role=UserRole.EMPLOYEE,
            employee_profile=taylor,
        ),
    ])
    db.commit()

    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    manager_headers = {"Authorization": f"Bearer {manager_login.json()['access_token']}"}
    sam_login = client.post(
        "/api/auth/login",
        json={"username": "sam", "password": "Employee123!"},
    )
    sam_headers = {"Authorization": f"Bearer {sam_login.json()['access_token']}"}
    taylor_login = client.post(
        "/api/auth/login",
        json={"username": "taylor", "password": "Employee123!"},
    )
    taylor_headers = {"Authorization": f"Bearer {taylor_login.json()['access_token']}"}

    today = date.today()
    days_until_sunday = (6 - today.weekday()) % 7
    week_start = today + timedelta(days=days_until_sunday + 7)
    schedule_response = client.get(
        f"/api/schedules?week_start={week_start}",
        headers=manager_headers,
    )
    schedule_id = schedule_response.json()["id"]
    open_shift_response = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json={
            "position_id": concessions.id,
            "starts_at": f"{week_start}T10:00",
            "ends_at": f"{week_start}T14:00",
        },
    )
    assert open_shift_response.status_code == 201
    assert open_shift_response.json()["employee_name"] == "Open shift"
    forbidden_manager_open_shift = client.post(
        f"/api/schedules/{schedule_id}/shifts",
        headers=manager_headers,
        json={
            "position_id": manager_position.id,
            "starts_at": f"{week_start}T15:00",
            "ends_at": f"{week_start}T19:00",
        },
    )
    assert forbidden_manager_open_shift.status_code == 400

    published = client.post(f"/api/schedules/{schedule_id}/publish", headers=manager_headers)
    assert published.status_code == 200
    sam_open_shifts = client.get("/api/me/open-shifts", headers=sam_headers)
    assert len(sam_open_shifts.json()) == 1
    assert sam_open_shifts.json()[0]["position_name"] == "Concessions"
    assert sam_open_shifts.json()[0]["starts_at"].startswith(f"{week_start}T10:00")
    assert client.get("/api/me/open-shifts", headers=manager_headers).status_code == 403

    shift_id = open_shift_response.json()["id"]
    sam_request = client.post(
        f"/api/open-shifts/{shift_id}/requests",
        headers=sam_headers,
    )
    taylor_request = client.post(
        f"/api/open-shifts/{shift_id}/requests",
        headers=taylor_headers,
    )
    assert sam_request.status_code == 201
    assert taylor_request.status_code == 201
    pending = client.get("/api/open-shift-requests", headers=manager_headers)
    assert len(pending.json()) == 2
    availability = [{"weekday": day, "available": False} for day in range(7)]
    assert client.put("/api/me/availability", headers=sam_headers, json={"rules": availability}).status_code == 200
    warning = client.patch(
        f"/api/open-shift-requests/{sam_request.json()['id']}",
        headers=manager_headers,
        json={"status": "approved"},
    )
    assert warning.status_code == 409
    assert warning.json()["detail"]["code"] == "availability_warning"
    db.refresh(db.get(Shift, shift_id))
    assert db.get(Shift, shift_id).employee_profile_id is None
    approved = client.patch(
        f"/api/open-shift-requests/{sam_request.json()['id']}",
        headers=manager_headers,
        json={"status": "approved", "override_availability": True},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"
    db.refresh(db.get(Shift, shift_id))
    assert db.get(Shift, shift_id).employee_profile_id == sam.id
    taylor_requests = client.get("/api/me/open-shift-requests", headers=taylor_headers)
    assert taylor_requests.json()[0]["status"] == "not_selected"


def test_operating_hours_holidays_and_week_overrides_appear_on_calendar(client, db):
    seed_database(db)
    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    headers = {"Authorization": f"Bearer {manager_login.json()['access_token']}"}

    calendar = client.get(
        "/api/calendar?start_date=2026-12-27&end_date=2027-01-02",
        headers=headers,
    )
    assert calendar.status_code == 200
    days = {day["service_date"]: day for day in calendar.json()}
    assert days["2026-12-31"]["holiday_name"] == "New Year's Eve"
    assert days["2027-01-01"]["holiday_name"] == "New Year's Day"
    assert days["2026-12-31"]["opens_at"].startswith("13:00")
    assert days["2026-12-31"]["closes_at"].startswith("21:00")
    assert days["2027-01-01"]["opens_at"].startswith("12:30")
    assert days["2027-01-01"]["closes_at"].startswith("21:50")
    regular_hours = client.get("/api/operating-hours", headers=headers)
    assert regular_hours.status_code == 200
    assert len(regular_hours.json()) == 7
    assert regular_hours.json()[0]["opens_at"].startswith("11:00")

    weekly_schedule = client.get(
        "/api/schedules?week_start=2026-12-27",
        headers=headers,
    )
    month_schedules = client.get(
        "/api/schedules/range?start_date=2026-12-27&end_date=2027-01-02",
        headers=headers,
    )
    assert month_schedules.status_code == 200
    assert weekly_schedule.json()["id"] in {schedule["id"] for schedule in month_schedules.json()}

    weekly = client.get(
        "/api/operating-hours/week?week_start=2026-12-27",
        headers=headers,
    )
    assert weekly.status_code == 200
    updated_days = weekly.json()["days"]
    custom_day = next(day for day in updated_days if day["service_date"] == "2026-12-31")
    assert custom_day["is_override"] is True
    custom_day["closes_at"] = "22:00"
    saved_week = client.put(
        "/api/operating-hours/week",
        headers=headers,
        json={"week_start": "2026-12-27", "days": updated_days},
    )
    assert saved_week.status_code == 200
    updated_calendar = client.get(
        "/api/calendar?start_date=2026-12-31&end_date=2026-12-31",
        headers=headers,
    )
    assert updated_calendar.json()[0]["closes_at"].startswith("22:00")

    added_holiday = client.post(
        "/api/holidays",
        headers=headers,
        json={"holiday_date": "2026-12-30", "name": "Team Celebration"},
    )
    assert added_holiday.status_code == 201
    assert added_holiday.json()["is_default"] is False
    marked_calendar = client.get(
        "/api/calendar?start_date=2026-12-30&end_date=2026-12-30",
        headers=headers,
    )
    assert marked_calendar.json()[0]["holiday_name"] == "Team Celebration"
    deleted = client.delete(f"/api/holidays/{added_holiday.json()['id']}", headers=headers)
    assert deleted.status_code == 204

    built_in = next(
        holiday for holiday in client.get(
            "/api/holidays?start_date=2026-12-31&end_date=2026-12-31",
            headers=headers,
        ).json()
        if holiday["name"] == "New Year's Eve"
    )
    cannot_delete_builtin = client.delete(f"/api/holidays/{built_in['id']}", headers=headers)
    assert cannot_delete_builtin.status_code == 409


def test_manager_copies_shifts_to_an_empty_next_week(client, db):
    seed_database(db)
    concessions = db.query(Position).filter(Position.name == "Concessions").one()
    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    headers = {"Authorization": f"Bearer {manager_login.json()['access_token']}"}

    source = client.get("/api/schedules?week_start=2026-01-04", headers=headers).json()
    source_shift = client.post(
        f"/api/schedules/{source['id']}/shifts",
        headers=headers,
        json={
            "position_id": concessions.id,
            "starts_at": "2026-01-04T10:00",
            "ends_at": "2026-01-04T14:00",
        },
    )
    assert source_shift.status_code == 201

    copied = client.post(
        f"/api/schedules/{source['id']}/copy-next-week",
        headers=headers,
    )
    assert copied.status_code == 200
    assert copied.json()["week_start"] == "2026-01-11"
    assert copied.json()["status"] == "DRAFT"
    assert len(copied.json()["shifts"]) == 1
    assert copied.json()["shifts"][0]["starts_at"].startswith("2026-01-11T10:00")
    assert copied.json()["shifts"][0]["ends_at"].startswith("2026-01-11T14:00")


def test_copy_converts_inactive_staff_shifts_to_open_shifts(client, db):
    seed_database(db)
    position = db.query(Position).filter(Position.name == "Concessions").one()
    former = EmployeeProfile(first_name="Former", last_name="Staff", positions=[position])
    current = EmployeeProfile(first_name="Current", last_name="Staff", positions=[position])
    db.add_all([former, current])
    db.commit()
    login = client.post("/api/auth/login", json={"username": "manager", "password": "Manager123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    source = client.get("/api/schedules?week_start=2026-01-04", headers=headers).json()
    for employee_id, starts_at, ends_at in (
        (former.id, "2026-01-04T10:00", "2026-01-04T12:00"),
        (current.id, "2026-01-04T12:00", "2026-01-04T14:00"),
        (None, "2026-01-04T14:00", "2026-01-04T16:00"),
    ):
        response = client.post(
            f"/api/schedules/{source['id']}/shifts",
            headers=headers,
            json={
                "employee_profile_id": employee_id,
                "position_id": position.id,
                "starts_at": starts_at,
                "ends_at": ends_at,
            },
        )
        assert response.status_code == 201
    former.active = False
    db.commit()

    copied = client.post(f"/api/schedules/{source['id']}/copy-next-week", headers=headers)
    assert copied.status_code == 200
    shifts = copied.json()["shifts"]
    assert len(shifts) == 3
    assert [shift["employee_profile_id"] for shift in shifts] == [None, current.id, None]
    assert [shift["starts_at"][:16] for shift in shifts] == [
        "2026-01-11T10:00", "2026-01-11T12:00", "2026-01-11T14:00",
    ]
    assert client.get("/api/schedules?week_start=2026-01-04", headers=headers).json()["shifts"][0]["employee_profile_id"] == former.id


def test_copy_requires_explicit_override_for_unavailable_employees(client, db):
    seed_database(db)
    position = db.query(Position).filter(Position.name == "Concessions").one()
    employee = EmployeeProfile(first_name="Sam", last_name="Rivera", positions=[position])
    db.add(employee)
    db.flush()
    source = Schedule(week_start=date(2026, 1, 4))
    db.add(source)
    db.add(Shift(schedule=source, employee=employee, position=position,
                 starts_at=datetime(2026, 1, 4, 10), ends_at=datetime(2026, 1, 4, 12)))
    db.add_all([AvailabilityRule(employee=employee, weekday=day, available=False) for day in range(7)])
    db.commit()
    login = client.post("/api/auth/login", json={"username": "manager", "password": "Manager123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    warning = client.post(f"/api/schedules/{source.id}/copy-next-week", headers=headers)
    assert warning.status_code == 409
    assert warning.json()["detail"]["code"] == "availability_warning"
    assert "Sam Rivera" in warning.json()["detail"]["message"]
    assert client.get("/api/schedules?week_start=2026-01-11", headers=headers).json()["shifts"] == []
    copied = client.post(f"/api/schedules/{source.id}/copy-next-week?override_availability=true", headers=headers)
    assert copied.status_code == 200
    assert copied.json()["shifts"][0]["availability_warning"] is True


def test_copy_refuses_inactive_manager_shift_without_partial_copy(client, db):
    seed_database(db)
    position = db.query(Position).filter(Position.name == "Manager").one()
    former = EmployeeProfile(first_name="Former", last_name="Manager", positions=[position])
    db.add(former)
    db.commit()
    login = client.post("/api/auth/login", json={"username": "manager", "password": "Manager123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    source = client.get("/api/schedules?week_start=2026-01-04", headers=headers).json()
    created = client.post(
        f"/api/schedules/{source['id']}/shifts",
        headers=headers,
        json={
            "employee_profile_id": former.id,
            "position_id": position.id,
            "starts_at": "2026-01-04T10:00",
            "ends_at": "2026-01-04T12:00",
        },
    )
    assert created.status_code == 201
    former.active = False
    db.commit()

    copied = client.post(f"/api/schedules/{source['id']}/copy-next-week", headers=headers)
    assert copied.status_code == 409
    assert "Former Manager" in copied.json()["detail"]
    assert client.get("/api/schedules?week_start=2026-01-11", headers=headers).json()["shifts"] == []


def test_copy_schedule_refuses_to_overwrite_an_occupied_next_week(client, db):
    seed_database(db)
    concessions = db.query(Position).filter(Position.name == "Concessions").one()
    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    headers = {"Authorization": f"Bearer {manager_login.json()['access_token']}"}

    source = client.get("/api/schedules?week_start=2026-01-04", headers=headers).json()
    target = client.get("/api/schedules?week_start=2026-01-11", headers=headers).json()
    for schedule_id, starts_at, ends_at in (
        (source["id"], "2026-01-04T10:00", "2026-01-04T11:00"),
        (target["id"], "2026-01-11T12:00", "2026-01-11T14:00"),
    ):
        created = client.post(
            f"/api/schedules/{schedule_id}/shifts",
            headers=headers,
            json={"position_id": concessions.id, "starts_at": starts_at, "ends_at": ends_at},
        )
        assert created.status_code == 201

    refused = client.post(
        f"/api/schedules/{source['id']}/copy-next-week",
        headers=headers,
    )
    assert refused.status_code == 409
    assert "already has shifts" in refused.json()["detail"]
    still_one_shift = client.get("/api/schedules?week_start=2026-01-11", headers=headers)
    assert len(still_one_shift.json()["shifts"]) == 1
