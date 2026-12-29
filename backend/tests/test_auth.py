from app.main import seed_database
from app.models import EmployeeProfile, Position, User, UserRole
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
