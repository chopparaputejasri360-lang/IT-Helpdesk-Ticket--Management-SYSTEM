from app import db, User, Ticket

def login(client, email, password):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=True)

def test_login_and_dashboard(client):
    response = login(client, "user@test.local", "UserPassword123")
    assert response.status_code == 200
    assert b"Dashboard" in response.data

def test_user_can_create_ticket(client, app):
    login(client, "user@test.local", "UserPassword123")
    response = client.post("/tickets/new", data={
        "title": "VPN not connecting",
        "description": "VPN client shows a connection error.",
        "category": "Network",
        "priority": "High",
    }, follow_redirects=True)
    assert response.status_code == 200
    with app.app_context():
        ticket = Ticket.query.first()
        assert ticket is not None
        assert ticket.priority == "High"
        assert ticket.status == "Open"

def test_user_cannot_open_admin_users_page(client):
    login(client, "user@test.local", "UserPassword123")
    assert client.get("/admin/users").status_code == 403

def test_admin_can_open_users_page(client):
    login(client, "admin@test.local", "AdminPassword123")
    response = client.get("/admin/users")
    assert response.status_code == 200
    assert b"Test User" in response.data
