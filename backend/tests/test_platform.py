import asyncio
import sys
from types import SimpleNamespace

import pytest

import start
from app.main import unhandled_error
from test_auth import client, login, csrf


def test_private_cache_and_origin_csrf(client, monkeypatch):
    monkeypatch.setenv("COOKIE_SECURE", "true")
    unauthenticated = client.get("/api/auth/me")
    assert unauthenticated.status_code == 401
    assert "no-store" in unauthenticated.headers["cache-control"]
    response = login(client)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert all(flag in cookie.lower() for flag in ("httponly", "secure", "samesite=lax"))
    assert "no-store" in response.headers["cache-control"]
    # Secure cookies require HTTPS; supply the cookie explicitly in this HTTP test client.
    session_cookie = cookie.split(";", 1)[0]
    headers = {"Cookie": session_cookie}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 403
    bad_origin = client.post("/api/auth/logout", headers={**headers, **csrf(response), "Origin": "https://invalid.example"})
    assert bad_origin.status_code == 403 and "no-store" in bad_origin.headers["cache-control"]
    logged_out = client.post("/api/auth/logout", headers={**headers, **csrf(response)})
    assert logged_out.status_code == 204 and "no-store" in logged_out.headers["cache-control"]
    assert "secure" in logged_out.headers["set-cookie"].lower()
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_forwarded_ip_is_not_trusted_by_application(client):
    for i in range(5):
        assert login(client, "missing", "incorrect",).status_code == 401
    result = client.post("/api/auth/login", headers={"X-Forwarded-For": "203.0.113.99"}, json={"username": "admin", "password": "wrong password"})
    assert result.status_code == 429


def test_unhandled_api_error_does_not_expose_details_or_allow_cache():
    request = SimpleNamespace(url=SimpleNamespace(path="/api/invoices"))
    result = asyncio.run(unhandled_error(request, ValueError("sensitive details")))
    assert result.status_code == 500 and "no-store" in result.headers["cache-control"]
    assert b"sensitive details" not in result.body


def test_start_command_validates_port_and_preserves_compose_commands(monkeypatch):
    calls = []
    def execute(program, args):
        calls.append((program, args))
    monkeypatch.setattr(start.os, "execvp", execute)
    monkeypatch.setattr(sys, "argv", ["start.py"])
    monkeypatch.setenv("PORT", "18234")
    monkeypatch.delenv("RAILWAY_MIGRATE_ON_START", raising=False)
    start.main()
    assert calls[0][0] == "uvicorn"
    assert calls[0][1][-3:] == ["--port", "18234", "--no-proxy-headers"]
    monkeypatch.setenv("PORT", "0")
    with pytest.raises(SystemExit):
        start.main()
    monkeypatch.setattr(sys, "argv", ["start.py", "alembic", "upgrade", "head"])
    start.main()
    assert calls[-1] == ("alembic", ["alembic", "upgrade", "head"])


def test_railway_requires_correct_volume_and_db(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/pos.db")
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        start.prepare_volume()
    monkeypatch.setenv("DATABASE_URL", "sqlite:////data/pos.db")
    monkeypatch.setattr(start.os.path, "ismount", lambda path: False)
    with pytest.raises(SystemExit, match="volumen"):
        start.prepare_volume()


def test_railway_runs_migrations_before_server(monkeypatch):
    events = []
    monkeypatch.setattr(sys, "argv", ["start.py"])
    monkeypatch.setenv("RAILWAY_MIGRATE_ON_START", "1")
    monkeypatch.setenv("PORT", "8123")
    monkeypatch.setattr(start, "prepare_volume", lambda: events.append("volume"))
    monkeypatch.setattr(start.subprocess, "run", lambda command, check: events.append(command))
    monkeypatch.setattr(start.os, "execvp", lambda program, args: events.append(args))
    start.main()
    assert events[0] == "volume"
    assert events[1] == ["alembic", "upgrade", "head"]
    assert events[2][-3:] == ["--port", "8123", "--no-proxy-headers"]
    events.clear()
    monkeypatch.delenv("RAILWAY_MIGRATE_ON_START")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT", "test")
    start.main()
    assert events[1] == ["alembic", "upgrade", "head"]
