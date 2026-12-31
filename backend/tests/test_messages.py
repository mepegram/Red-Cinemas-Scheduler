from app.main import seed_database
from app.models import EmployeeProfile, Position, TeamMessage, User, UserRole
from app.security import hash_password


def test_team_chat_and_manager_announcements_are_visible_to_team(client, db):
    seed_database(db)
    concessions = db.query(Position).filter_by(name="Concessions").one()
    manager_position = db.query(Position).filter_by(name="Manager").one()
    staff = EmployeeProfile(first_name="Sam", last_name="Staff", positions=[concessions])
    supervisor = EmployeeProfile(first_name="Lee", last_name="Manager", positions=[manager_position])
    db.add_all([
        User(username="staff", role=UserRole.EMPLOYEE, password_hash=hash_password("Employee123!"), employee_profile=staff),
        User(username="supervisor", role=UserRole.EMPLOYEE, password_hash=hash_password("Employee123!"), employee_profile=supervisor),
    ])
    db.commit()
    staff_token = client.post("/api/auth/login", json={"username": "staff", "password": "Employee123!"}).json()["access_token"]
    manager_token = client.post("/api/auth/login", json={"username": "supervisor", "password": "Employee123!"}).json()["access_token"]
    staff_headers = {"Authorization": f"Bearer {staff_token}"}
    manager_headers = {"Authorization": f"Bearer {manager_token}"}

    assert client.get("/api/messages?channel=chat").status_code in (401, 403)
    assert client.post("/api/messages", headers=staff_headers, json={"channel": "announcements", "content": "not allowed"}).status_code == 403
    assert client.post("/api/messages", headers=staff_headers, json={"channel": "chat", "content": "  "}).status_code == 422
    chat = client.post("/api/messages", headers=staff_headers, json={"channel": "chat", "content": "  Hello team!  "})
    announcement = client.post("/api/messages", headers=manager_headers, json={"channel": "announcements", "content": "Meeting tomorrow"})
    assert chat.status_code == announcement.status_code == 201
    assert chat.json()["author_name"] == "Sam Staff"
    assert chat.json()["content"] == "Hello team!"
    assert announcement.json()["author_name"] == "Lee Manager"
    assert [message["id"] for message in client.get("/api/messages?channel=chat", headers=manager_headers).json()] == [chat.json()["id"]]
    assert [message["id"] for message in client.get("/api/messages?channel=announcements", headers=staff_headers).json()] == [announcement.json()["id"]]


def test_message_pagination_loads_older_and_newer_messages(client, db):
    seed_database(db)
    manager = db.query(User).filter_by(username="manager").one()
    db.add_all([TeamMessage(channel="chat", author_id=manager.id, content=f"Message {n}") for n in range(55)])
    db.commit()
    token = client.post("/api/auth/login", json={"username": "manager", "password": "Manager123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    latest = client.get("/api/messages?channel=chat", headers=headers).json()
    assert len(latest) == 50
    older = client.get(f"/api/messages?channel=chat&before_id={latest[0]['id']}", headers=headers).json()
    assert [message["content"] for message in older] == [f"Message {n}" for n in range(5)]
    newer = client.get(f"/api/messages?channel=chat&after_id={older[-1]['id']}", headers=headers).json()
    assert [message["id"] for message in newer] == [message["id"] for message in latest]
    assert client.get("/api/messages?channel=chat&before_id=5&after_id=1", headers=headers).status_code == 400
