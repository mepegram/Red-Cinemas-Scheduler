from app.main import seed_database
from app.db import migrate_nullable_fields
from app.models import EmployeeProfile, Position


def test_manager_can_add_remove_and_reactivate_employee(client, db):
    seed_database(db)
    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    manager_token = manager_login.json()["access_token"]
    manager_headers = {"Authorization": f"Bearer {manager_token}"}
    position = db.query(Position).filter(Position.name == "Ushers").first()

    positions_response = client.get("/api/employees/positions", headers=manager_headers)
    assert positions_response.status_code == 200
    assert {item["name"] for item in positions_response.json()} == {
        "Concessions",
        "Ushers",
        "Manager",
    }
    assert any(item["id"] == position.id for item in positions_response.json())

    create_response = client.post(
        "/api/employees",
        headers=manager_headers,
        json={
            "first_name": "Taylor",
            "last_name": "Morgan",
            "phone": "555-0101",
            "position_ids": [position.id],
        },
    )
    assert create_response.status_code == 201
    employee_id = create_response.json()["id"]
    assert create_response.json()["employee_id"] is None
    assert create_response.json()["email"] is None
    assert create_response.json()["phone"] == "555-0101"
    assert create_response.json()["positions"][0]["name"] == "Ushers"
    employee_summary = next(
        item for item in client.get("/api/employees", headers=manager_headers).json()
        if item["id"] == employee_id
    )
    assert employee_summary["has_account"] is False

    invitation_response = client.post(
        f"/api/employees/{employee_id}/invitations",
        headers=manager_headers,
    )
    registration_response = client.post(
        "/api/auth/register",
        json={
            "invitation_code": invitation_response.json()["code"],
            "username": "taylor",
            "email": "taylor@redcinemas.demo",
            "password": "Employee123!",
        },
    )
    assert registration_response.status_code == 201
    employee_summary = next(
        item for item in client.get("/api/employees", headers=manager_headers).json()
        if item["id"] == employee_id
    )
    assert employee_summary["has_account"] is True

    remove_response = client.delete(
        f"/api/employees/{employee_id}",
        headers=manager_headers,
    )
    assert remove_response.status_code == 204
    assert client.post(
        "/api/auth/login",
        json={"username": "taylor", "password": "Employee123!"},
    ).status_code == 401

    employees_response = client.get("/api/employees", headers=manager_headers)
    employee = next(item for item in employees_response.json() if item["id"] == employee_id)
    assert employee["active"] is False

    reactivate_response = client.patch(
        f"/api/employees/{employee_id}",
        headers=manager_headers,
        json={"active": True},
    )
    assert reactivate_response.status_code == 200
    assert reactivate_response.json()["active"] is True
    assert client.post(
        "/api/auth/login",
        json={"username": "taylor", "password": "Employee123!"},
    ).status_code == 200


def test_seed_migrates_legacy_positions_without_losing_employee_assignments(db):
    concessions = Position(name="Concessions")
    usher = Position(name="Usher")
    box_office = Position(name="Box Office")
    team_lead = Position(name="Team Lead")
    manager = Position(name="Manager")
    employee = EmployeeProfile(
        first_name="Sam",
        last_name="Rivera",
        employee_id="RC-201",
        email="sam@redcinemas.demo",
        positions=[usher, box_office],
    )
    db.add_all([concessions, usher, box_office, team_lead, manager, employee])
    db.commit()

    seed_database(db)

    active_names = {
        position.name
        for position in db.query(Position).filter(Position.active.is_(True)).all()
    }
    assert active_names == {"Concessions", "Ushers", "Manager"}
    assert {position.name for position in employee.positions} == {"Ushers", "Box Office"}
    assert db.query(Position).filter(Position.name == "Box Office").one().active is False


def test_manager_can_correct_employee_name_without_disabling_account(client, db):
    seed_database(db)
    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    manager_headers = {
        "Authorization": f"Bearer {manager_login.json()['access_token']}"
    }
    usher = db.query(Position).filter(Position.name == "Ushers").one()
    create_response = client.post(
        "/api/employees",
        headers=manager_headers,
        json={
            "first_name": "Tayler",
            "last_name": "Morgan",
            "position_ids": [usher.id],
        },
    )
    employee_id = create_response.json()["id"]

    update_response = client.patch(
        f"/api/employees/{employee_id}",
        headers=manager_headers,
        json={"first_name": "Taylor", "last_name": "Morgan"},
    )

    assert update_response.status_code == 200
    assert update_response.json()["first_name"] == "Taylor"
    assert update_response.json()["last_name"] == "Morgan"
    assert update_response.json()["active"] is True


def test_sqlite_nullable_field_migration_preserves_existing_data_and_references():
    from sqlalchemy import create_engine, inspect
    from sqlalchemy.pool import StaticPool

    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE employee_profiles (
                id INTEGER NOT NULL PRIMARY KEY,
                first_name VARCHAR(100) NOT NULL,
                last_name VARCHAR(100) NOT NULL,
                employee_id VARCHAR(50) NOT NULL,
                email VARCHAR(255) NOT NULL,
                phone VARCHAR(30),
                employment_status VARCHAR(30) NOT NULL,
                preferred_weekly_hours INTEGER,
                hourly_pay_rate NUMERIC(10, 2),
                active BOOLEAN NOT NULL,
                created_at DATETIME NOT NULL
            )
            """
        )
        connection.exec_driver_sql(
            "CREATE TABLE employee_notes (employee_profile_id INTEGER "
            "REFERENCES employee_profiles(id) ON DELETE CASCADE)"
        )
        connection.exec_driver_sql("CREATE TABLE schedules (id INTEGER PRIMARY KEY)")
        connection.exec_driver_sql("CREATE TABLE positions (id INTEGER PRIMARY KEY)")
        connection.exec_driver_sql(
            """
            CREATE TABLE shifts (
                id INTEGER NOT NULL PRIMARY KEY,
                schedule_id INTEGER NOT NULL,
                employee_profile_id INTEGER NOT NULL,
                position_id INTEGER NOT NULL,
                starts_at DATETIME NOT NULL,
                ends_at DATETIME NOT NULL,
                created_at DATETIME NOT NULL,
                FOREIGN KEY(schedule_id) REFERENCES schedules (id) ON DELETE CASCADE,
                FOREIGN KEY(employee_profile_id) REFERENCES employee_profiles (id),
                FOREIGN KEY(position_id) REFERENCES positions (id)
            )
            """
        )
        connection.exec_driver_sql(
            "CREATE TABLE shift_notes (shift_id INTEGER REFERENCES shifts(id) ON DELETE CASCADE)"
        )
        connection.exec_driver_sql(
            """
            CREATE TABLE users (
                id INTEGER NOT NULL PRIMARY KEY,
                username VARCHAR(100) NOT NULL,
                email VARCHAR(255) NOT NULL,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(8) NOT NULL,
                active BOOLEAN NOT NULL,
                employee_profile_id INTEGER,
                UNIQUE (employee_profile_id),
                FOREIGN KEY(employee_profile_id) REFERENCES employee_profiles (id)
            )
            """
        )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX ix_users_username ON users (username)"
        )
        connection.exec_driver_sql("CREATE UNIQUE INDEX ix_users_email ON users (email)")
        connection.exec_driver_sql(
            """
            INSERT INTO employee_profiles (
                id, first_name, last_name, employee_id, email, employment_status,
                active, created_at
            ) VALUES (1, 'Taylor', 'Morgan', 'RC-101', 'taylor@example.com', 'active', 1, '2026-01-01')
            """
        )
        connection.exec_driver_sql("INSERT INTO employee_notes VALUES (1)")
        connection.exec_driver_sql("INSERT INTO schedules VALUES (1)")
        connection.exec_driver_sql("INSERT INTO positions VALUES (1)")
        connection.exec_driver_sql(
            """
            INSERT INTO shifts (
                id, schedule_id, employee_profile_id, position_id, starts_at, ends_at, created_at
            ) VALUES (1, 1, 1, 1, '2026-01-01 10:00:00', '2026-01-01 14:00:00', '2026-01-01')
            """
        )
        connection.exec_driver_sql("INSERT INTO shift_notes VALUES (1)")
        connection.exec_driver_sql(
            """
            INSERT INTO users (
                id, username, email, password_hash, role, active, employee_profile_id
            ) VALUES (1, 'taylor', 'taylor@example.com', 'hash', 'EMPLOYEE', 1, 1)
            """
        )

    migrate_nullable_fields(engine)

    columns = {column["name"]: column for column in inspect(engine).get_columns("employee_profiles")}
    user_columns = {column["name"]: column for column in inspect(engine).get_columns("users")}
    shift_columns = {column["name"]: column for column in inspect(engine).get_columns("shifts")}
    assert columns["employee_id"]["nullable"] is True
    assert columns["email"]["nullable"] is True
    assert user_columns["email"]["nullable"] is True
    assert shift_columns["employee_profile_id"]["nullable"] is True
    with engine.begin() as connection:
        employee = connection.exec_driver_sql(
            "SELECT first_name, employee_id, email FROM employee_profiles WHERE id = 1"
        ).one()
        assert tuple(employee) == ("Taylor", "RC-101", "taylor@example.com")
        user = connection.exec_driver_sql(
            "SELECT username, email, employee_profile_id FROM users WHERE id = 1"
        ).one()
        assert tuple(user) == ("taylor", "taylor@example.com", 1)
        assert connection.exec_driver_sql("SELECT employee_profile_id FROM employee_notes").scalar_one() == 1
        shift = connection.exec_driver_sql(
            "SELECT id, employee_profile_id FROM shifts WHERE id = 1"
        ).one()
        assert tuple(shift) == (1, 1)
        assert connection.exec_driver_sql("SELECT shift_id FROM shift_notes").scalar_one() == 1
        connection.exec_driver_sql(
            """
            INSERT INTO employee_profiles (
                first_name, last_name, employment_status, active, created_at
            ) VALUES ('Sam', 'Rivera', 'active', 1, '2026-01-02')
            """
        )
        connection.exec_driver_sql(
            """
            INSERT INTO users (username, password_hash, role, active)
            VALUES ('sam', 'hash', 'EMPLOYEE', 1)
            """
        )
        connection.exec_driver_sql(
            """
            INSERT INTO shifts (
                schedule_id, position_id, starts_at, ends_at, created_at
            ) VALUES (1, 1, '2026-01-02 10:00:00', '2026-01-02 14:00:00', '2026-01-02')
            """
        )
