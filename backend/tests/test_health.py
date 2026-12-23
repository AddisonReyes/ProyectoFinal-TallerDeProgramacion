from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app

client = TestClient(app)


def test_health_checks_database():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_reports_database_failure():
    with patch("app.routers.health.engine.connect", side_effect=OperationalError("SELECT 1", {}, Exception())):
        response = client.get("/api/health")
    assert response.status_code == 503
