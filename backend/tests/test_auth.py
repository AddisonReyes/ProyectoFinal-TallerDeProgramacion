from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.security import hasher
from app.database import Base, get_db
from app.main import app
from app.models import User
from app.routers.auth import _attempts

PASSWORD = "contraseña segura 123"
SECRET = "test-secret-" * 4


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    engine = create_engine(f"sqlite:///{(tmp_path / 'auth.db').as_posix()}", connect_args={"check_same_thread": False})
    @event.listens_for(engine, "connect")
    def foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions() as db:
        db.add_all([
            User(username="admin", full_name="Admin", role="admin", password_hash=hasher.hash(PASSWORD)),
            User(username="cashier", full_name="Cajero", role="cashier", password_hash=hasher.hash(PASSWORD)),
            User(username="disabled", full_name="Inactivo", role="cashier", is_active=False, password_hash=hasher.hash(PASSWORD)),
        ])
        db.commit()
    def override_db():
        with sessions() as db:
            yield db
    app.dependency_overrides[get_db] = override_db
    _attempts.clear()
    with TestClient(app, headers={"Origin": "http://localhost:3000"}) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def login(client, username="admin", password=PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def csrf(response):
    return {"X-CSRF-Token": response.json()["csrf_token"]}


def test_login_failure_disabled_and_rate_limit(client):
    for username in ("unknown", "disabled", "admin"):
        result = login(client, username, "incorrect password" if username == "admin" else PASSWORD)
        assert result.status_code == 401
        assert result.json()["detail"] == "Credenciales incorrectas"
    assert login(client).status_code == 200
    assert login(client).status_code == 200
    assert login(client).status_code == 429


def test_session_csrf_logout_and_cookie(client):
    assert client.get("/api/auth/me").status_code == 401
    result = login(client)
    assert result.status_code == 200
    assert "HttpOnly" in result.headers["set-cookie"] and "SameSite=lax" in result.headers["set-cookie"]
    assert "password_hash" not in result.text
    cookie = client.cookies.get("pos_session")
    assert client.get("/api/auth/me").json()["user"]["username"] == "admin"
    assert client.post("/api/auth/logout").status_code == 403
    assert client.post("/api/auth/logout", headers={"Origin": "http://evil.test", **csrf(result)}).status_code == 403
    assert client.post("/api/auth/logout", headers=csrf(result)).status_code == 204
    client.cookies.set("pos_session", cookie, domain="testserver.local", path="/")
    assert client.get("/api/auth/me").status_code == 401


def test_expired_and_invalid_tokens(client):
    client.cookies.set("pos_session", "bad.token.value")
    assert client.get("/api/auth/me").status_code == 401
    token = jwt.encode({"sub": "1", "jti": "x", "csrf": "x", "ver": 0,
                        "iat": datetime.now(timezone.utc) - timedelta(hours=2),
                        "exp": datetime.now(timezone.utc) - timedelta(hours=1)}, SECRET, algorithm="HS256")
    client.cookies.set("pos_session", token)
    assert client.get("/api/auth/me").status_code == 401


def test_roles_users_and_last_admin(client):
    cashier = login(client, "cashier")
    assert client.get("/api/users").status_code == 403
    assert client.post("/api/users", headers=csrf(cashier), json={"username": "new", "full_name": "New", "role": "cashier", "password": PASSWORD}).status_code == 403
    admin = login(client)
    headers = csrf(admin)
    assert client.patch("/api/users/1", headers=headers, json={"role": "cashier"}).status_code == 400
    assert client.delete("/api/users/1", headers=headers).status_code == 400
    created = client.post("/api/users", headers=headers, json={"username": "new", "full_name": "Nuevo", "role": "cashier", "password": PASSWORD})
    assert created.status_code == 201 and "password_hash" not in created.json()
    user_id = created.json()["id"]
    assert client.get("/api/users", params={"search": "Nue", "role": "cashier", "is_active": "true"}).json()["total"] == 1
    assert client.patch(f"/api/users/{user_id}", headers=headers, json={"full_name": "Editado"}).json()["full_name"] == "Editado"
    assert client.delete(f"/api/users/{user_id}", headers=headers).json()["is_active"] is False
    assert client.patch(f"/api/users/{user_id}", headers=headers, json={"is_active": True}).json()["is_active"] is True
    assert client.post("/api/users", headers=headers, json={"username": "new", "full_name": "Otro", "role": "cashier", "password": PASSWORD}).status_code == 409


def test_password_change_revokes_session(client):
    result = login(client)
    headers = csrf(result)
    assert client.post("/api/auth/change-password", headers=headers, json={"current_password": "wrong", "new_password": "nueva contraseña segura"}).status_code == 400
    assert client.post("/api/auth/change-password", headers=headers, json={"current_password": PASSWORD, "new_password": "nueva contraseña segura"}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    assert login(client, password=PASSWORD).status_code == 401
    assert login(client, password="nueva contraseña segura").status_code == 200


def test_role_and_status_changes_revoke_sessions(client):
    assert login(client, "cashier").status_code == 200
    old_cookie = client.cookies.get("pos_session")
    admin = login(client)
    admin_cookie = client.cookies.get("pos_session")
    headers = csrf(admin)
    assert client.patch("/api/users/2", headers=headers, json={"role": "admin"}).status_code == 200
    client.cookies.clear()
    client.cookies.set("pos_session", old_cookie, domain="testserver.local", path="/")
    assert client.get("/api/auth/me").status_code == 401
    assert login(client, "cashier").status_code == 200
    new_cookie = client.cookies.get("pos_session")
    client.cookies.clear()
    client.cookies.set("pos_session", admin_cookie, domain="testserver.local", path="/")
    assert client.delete("/api/users/2", headers=headers).status_code == 200
    client.cookies.clear()
    client.cookies.set("pos_session", new_cookie, domain="testserver.local", path="/")
    assert client.get("/api/auth/me").status_code == 401
    assert login(client, "cashier").status_code == 401
    client.cookies.clear()
    client.cookies.set("pos_session", admin_cookie, domain="testserver.local", path="/")
    assert client.patch("/api/users/2", headers=headers, json={"is_active": True}).status_code == 200
    assert login(client, "cashier").status_code == 200
