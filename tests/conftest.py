import pytest
from app import create_app, db, User

@pytest.fixture
def app(tmp_path):
    database = tmp_path / "test.db"
    app = create_app({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database}",
        "SECRET_KEY": "test-secret",
        "MAIL_SUPPRESS_SEND": True,
    })
    with app.app_context():
        db.drop_all()
        db.create_all()
        admin = User(name="Test Admin", email="admin@test.local", role="admin")
        admin.set_password("AdminPassword123")
        user = User(name="Test User", email="user@test.local", role="user")
        user.set_password("UserPassword123")
        db.session.add_all([admin, user])
        db.session.commit()
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()

@pytest.fixture
def client(app):
    return app.test_client()
