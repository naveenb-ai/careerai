"""Regression tests for health endpoint readiness reporting."""

from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.database import get_db
from app.main import health_check


def _health_app(db):
    app = FastAPI()
    app.get("/health")(health_check)
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app)


def _scheduler_status():
    return {
        "is_running": False,
        "last_run_at": None,
        "total_runs": 2,
        "total_failures": 0,
        "last_error": None,
    }


def test_health_returns_200_when_database_is_connected():
    db = MagicMock()
    db.execute.return_value = MagicMock()

    with patch("app.main.scraper_scheduler.get_status", return_value=_scheduler_status()):
        response = _health_app(db).get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["database"] == "connected"
    db.execute.assert_called_once()


def test_health_returns_503_when_database_is_disconnected():
    db = MagicMock()
    db.execute.side_effect = OperationalError(
        "SELECT 1", {}, Exception("database unavailable")
    )

    with patch("app.main.scraper_scheduler.get_status", return_value=_scheduler_status()):
        response = _health_app(db).get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "unhealthy"
    assert response.json()["database"] == "disconnected"
