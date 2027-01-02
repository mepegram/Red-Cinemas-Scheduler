from app.main import seed_database
from app.models import Position


def test_batch_blackouts_are_atomic_and_manager_only(client, db):
    seed_database(db)
    token = client.post("/api/auth/login", json={"username": "manager", "password": "Manager123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    payload = {"name": "Opening", "dates": ["2027-05-01", "2027-05-03"]}
    assert client.post("/api/blackout-dates/batch", json=payload).status_code == 401
    result = client.post("/api/blackout-dates/batch", headers=headers, json=payload)
    assert result.status_code == 201
    assert [item["blackout_date"] for item in result.json()] == payload["dates"]
    conflict = client.post("/api/blackout-dates/batch", headers=headers, json={"name": "Another", "dates": ["2027-05-02", "2027-05-03"]})
    assert conflict.status_code == 409
    assert {item["blackout_date"] for item in client.get("/api/blackout-dates", headers=headers).json()} == set(payload["dates"])


def test_manager_blackout_blocks_time_off_and_can_be_removed(client, db):
    seed_database(db)
    manager_login = client.post(
        "/api/auth/login",
        json={"username": "manager", "password": "Manager123!"},
    )
    manager_headers = {
        "Authorization": f"Bearer {manager_login.json()['access_token']}"
    }
    usher = db.query(Position).filter(Position.name == "Ushers").one()
    employee = client.post(
        "/api/employees",
        headers=manager_headers,
        json={
            "first_name": "Taylor",
            "last_name": "Morgan",
            "position_ids": [usher.id],
        },
    ).json()
    invitation = client.post(
        f"/api/employees/{employee['id']}/invitations",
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
    assert client.post(
        "/api/blackout-dates",
        headers=employee_headers,
        json={"blackout_date": "2027-01-16", "name": "Employee-created"},
    ).status_code == 403

    created = client.post(
        "/api/blackout-dates",
        headers=manager_headers,
        json={"blackout_date": "2027-01-15", "name": "Opening weekend"},
    )
    assert created.status_code == 201
    assert created.json()["name"] == "Opening weekend"
    assert client.post(
        "/api/blackout-dates",
        headers=manager_headers,
        json={"blackout_date": "2027-01-15", "name": "Duplicate date"},
    ).status_code == 409

    assert client.get(
        "/api/blackout-dates",
        headers=employee_headers,
    ).json()[0]["blackout_date"] == "2027-01-15"
    blocked_request = client.post(
        "/api/time-off",
        headers=employee_headers,
        json={
            "start_date": "2027-01-14",
            "end_date": "2027-01-16",
            "note": "Family trip",
        },
    )
    assert blocked_request.status_code == 409
    assert "Opening weekend" in blocked_request.json()["detail"]

    assert client.delete(
        f"/api/blackout-dates/{created.json()['id']}",
        headers=manager_headers,
    ).status_code == 204
    allowed_request = client.post(
        "/api/time-off",
        headers=employee_headers,
        json={
            "start_date": "2027-01-14",
            "end_date": "2027-01-16",
            "note": "Family trip",
        },
    )
    assert allowed_request.status_code == 201
