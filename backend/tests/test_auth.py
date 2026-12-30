from datetime import datetime, timezone

from app.main import seed_database
from app.models import EmployeeInvitation, EmployeeProfile, Position, User, UserRole
from app.security import hash_password


def login(client, username="manager", password="Manager123!"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_manager_login(client, db):
    seed_database(db)
    response = login(client)
    assert response.status_code == 200
    assert response.json()["role"] == "MANAGER"


def test_employee_cannot_create_employee(client, db):
    employee = EmployeeProfile(
        first_name="Sam",
        last_name="Rivera",
        employee_id="RC-100",
        email="sam@redcinemas.demo",
    )
    db.add(employee)
    db.flush()
    user = User(
        username="sam",
        email="sam@redcinemas.demo",
        password_hash=hash_password("Employee123!"),
        role=UserRole.EMPLOYEE,
        employee_profile_id=employee.id,
    )
    db.add(user)
    db.commit()

    login_response = login(client, "sam", "Employee123!")
    token = login_response.json()["access_token"]
    response = client.post(
        "/api/employees",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "first_name": "Taylor",
            "last_name": "Morgan",
            "employee_id": "RC-101",
            "email": "taylor@redcinemas.demo",
        },
    )
    assert response.status_code == 403


def test_invitation_registration(client, db):
    seed_database(db)
    manager_login = login(client)
    token = manager_login.json()["access_token"]
    position = db.query(Position).filter(Position.name == "Ushers").first()

    create_response = client.post(
        "/api/employees",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "first_name": "Sam",
            "last_name": "Rivera",
            "employee_id": "RC-100",
            "email": "sam@redcinemas.demo",
            "position_ids": [position.id],
        },
    )
    assert create_response.status_code == 201
    employee_id = create_response.json()["id"]

    invitation_response = client.post(
        f"/api/employees/{employee_id}/invitations",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert invitation_response.status_code == 200
    code = invitation_response.json()["code"]

    registration = client.post(
        "/api/auth/register",
        json={
            "invitation_code": code,
            "username": "sam",
            "password": "Employee123!",
        },
    )
    assert registration.status_code == 201
    assert registration.json()["role"] == "EMPLOYEE"
    employee_token = registration.json()["access_token"]
    profile_response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {employee_token}"},
    )
    assert profile_response.status_code == 200
    assert profile_response.json()["email"] is None

    reused = client.post(
        "/api/auth/register",
        json={
            "invitation_code": code,
            "username": "sam2",
            "email": "sam2@redcinemas.demo",
            "password": "Employee123!",
        },
    )
    assert reused.status_code == 400


def test_manager_invitation_registers_account_linked_to_manager_profile(client, db):
    seed_database(db)
    manager_token = login(client).json()["access_token"]
    manager_position = db.query(Position).filter(Position.name == "Manager").one()
    profile = EmployeeProfile(
        first_name="Taylor",
        last_name="Manager",
        active=True,
        employment_status="active",
        positions=[manager_position],
    )
    db.add(profile)
    db.commit()

    invitation_response = client.post(
        f"/api/employees/{profile.id}/invitations",
        headers={"Authorization": f"Bearer {manager_token}"},
        json={"role": "MANAGER"},
    )
    assert invitation_response.status_code == 200

    registration = client.post(
        "/api/auth/register",
        json={
            "invitation_code": invitation_response.json()["code"],
            "username": "taylor-manager",
            "password": "ManagerAccount123!",
        },
    )
    assert registration.status_code == 201
    assert registration.json()["role"] == "MANAGER"

    manager_account = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {registration.json()['access_token']}"},
    )
    assert manager_account.status_code == 200
    assert manager_account.json()["employee_profile"]["id"] == profile.id


def test_employee_role_on_manager_position_gets_manager_access_and_can_edit_schedule(client, db):
    seed_database(db)
    manager_token = login(client).json()["access_token"]
    manager_headers = {"Authorization": f"Bearer {manager_token}"}
    manager_position = db.query(Position).filter(Position.name == "Manager").one()
    manager_profile = EmployeeProfile(
        first_name="Taylor",
        last_name="Manager",
        active=True,
        employment_status="active",
        positions=[manager_position],
    )
    employee_position = db.query(Position).filter(Position.name == "Ushers").one()
    employee_profile = EmployeeProfile(
        first_name="Jordan",
        last_name="Usher",
        active=True,
        employment_status="active",
        positions=[employee_position],
    )
    db.add_all([manager_profile, employee_profile])
    db.commit()

    manager_invitation = client.post(
        f"/api/employees/{manager_profile.id}/invitations",
        headers=manager_headers,
    )
    manager_registration = client.post(
        "/api/auth/register",
        json={
            "invitation_code": manager_invitation.json()["code"],
            "username": "position-manager",
            "password": "ManagerAccount123!",
        },
    )
    assert manager_registration.status_code == 201
    assert manager_registration.json()["role"] == "MANAGER"
    assert (
        db.query(User).filter(User.username == "position-manager").one().role
        == UserRole.EMPLOYEE
    )
    manager_login = login(client, "position-manager", "ManagerAccount123!")
    assert manager_login.status_code == 200
    assert manager_login.json()["role"] == "MANAGER"
    position_manager_headers = {
        "Authorization": f"Bearer {manager_login.json()['access_token']}"
    }
    manager_me = client.get("/api/auth/me", headers=position_manager_headers)
    assert manager_me.status_code == 200
    assert manager_me.json()["role"] == "MANAGER"

    schedule = client.get(
        "/api/schedules?week_start=2026-12-27",
        headers=position_manager_headers,
    )
    assert schedule.status_code == 200
    own_schedule = client.get(
        "/api/me/schedule?week_start=2026-12-27",
        headers=position_manager_headers,
    )
    assert own_schedule.status_code == 200
    created_shift = client.post(
        f"/api/schedules/{schedule.json()['id']}/shifts",
        headers=position_manager_headers,
        json={
            "employee_profile_id": manager_profile.id,
            "position_id": manager_position.id,
            "starts_at": "2026-12-27T11:00",
            "ends_at": "2026-12-27T15:00",
            "override_availability": True,
        },
    )
    assert created_shift.status_code == 201

    employee_invitation = client.post(
        f"/api/employees/{employee_profile.id}/invitations",
        headers=manager_headers,
    )
    employee_registration = client.post(
        "/api/auth/register",
        json={
            "invitation_code": employee_invitation.json()["code"],
            "username": "position-employee",
            "password": "Employee123!",
        },
    )
    assert employee_registration.status_code == 201
    assert employee_registration.json()["role"] == "EMPLOYEE"
    employee_headers = {
        "Authorization": f"Bearer {employee_registration.json()['access_token']}"
    }
    assert client.get(
        "/api/schedules?week_start=2026-12-27",
        headers=employee_headers,
    ).status_code == 403


def test_manager_link_is_one_time_and_enables_only_own_employee_schedule(client, db):
    seed_database(db)
    manager_token = login(client).json()["access_token"]
    manager_position = db.query(Position).filter(Position.name == "Manager").one()
    profile = EmployeeProfile(
        first_name="Morgan",
        last_name="Manager",
        active=True,
        employment_status="active",
        positions=[manager_position],
    )
    db.add(profile)
    db.commit()
    headers = {"Authorization": f"Bearer {manager_token}"}

    usher_position = db.query(Position).filter(Position.name == "Ushers").one()
    usher_profile = EmployeeProfile(
        first_name="Taylor",
        last_name="Usher",
        active=True,
        employment_status="active",
        positions=[usher_position],
    )
    db.add(usher_profile)
    db.commit()
    wrong_profile = client.post(
        "/api/auth/me/manager-profile",
        headers=headers,
        json={"employee_profile_id": usher_profile.id},
    )
    assert wrong_profile.status_code == 409

    pending_invitation = client.post(
        f"/api/employees/{profile.id}/invitations",
        headers=headers,
        json={"role": "MANAGER"},
    )
    assert pending_invitation.status_code == 200
    blocked_link = client.post(
        "/api/auth/me/manager-profile",
        headers=headers,
        json={"employee_profile_id": profile.id},
    )
    assert blocked_link.status_code == 409
    invitation = db.query(EmployeeInvitation).one()
    invitation.revoked_at = datetime.now(timezone.utc)
    db.commit()

    linked = client.post(
        "/api/auth/me/manager-profile",
        headers=headers,
        json={"employee_profile_id": profile.id},
    )
    assert linked.status_code == 200
    assert linked.json()["employee_profile"]["id"] == profile.id

    own_schedule = client.get(
        "/api/me/schedule?week_start=2026-12-27",
        headers=headers,
    )
    assert own_schedule.status_code == 200
    assert own_schedule.json()["shifts"] == []
    assert client.get("/api/me/shift-trades", headers=headers).status_code == 200
    assert client.get(
        "/api/me/shift-trades/available-shifts",
        headers=headers,
    ).status_code == 200

    linked_again = client.post(
        "/api/auth/me/manager-profile",
        headers=headers,
        json={"employee_profile_id": profile.id},
    )
    assert linked_again.status_code == 409


def test_manager_invitation_requires_manager_position(client, db):
    seed_database(db)
    manager_token = login(client).json()["access_token"]
    usher_position = db.query(Position).filter(Position.name == "Ushers").one()
    profile = EmployeeProfile(
        first_name="Jordan",
        last_name="Usher",
        active=True,
        employment_status="active",
        positions=[usher_position],
    )
    db.add(profile)
    db.commit()

    response = client.post(
        f"/api/employees/{profile.id}/invitations",
        headers={"Authorization": f"Bearer {manager_token}"},
        json={"role": "MANAGER"},
    )
    assert response.status_code == 409


def test_manager_invitation_rechecks_profile_before_granting_access(client, db):
    seed_database(db)
    manager_token = login(client).json()["access_token"]
    manager_position = db.query(Position).filter(Position.name == "Manager").one()
    profile = EmployeeProfile(
        first_name="Casey",
        last_name="Manager",
        active=True,
        employment_status="active",
        positions=[manager_position],
    )
    db.add(profile)
    db.commit()
    invitation_response = client.post(
        f"/api/employees/{profile.id}/invitations",
        headers={"Authorization": f"Bearer {manager_token}"},
        json={"role": "MANAGER"},
    )
    assert invitation_response.status_code == 200

    usher_position = db.query(Position).filter(Position.name == "Ushers").one()
    profile.positions = [usher_position]
    db.commit()
    registration = client.post(
        "/api/auth/register",
        json={
            "invitation_code": invitation_response.json()["code"],
            "username": "casey-manager",
            "password": "ManagerAccount123!",
        },
    )
    assert registration.status_code == 409
