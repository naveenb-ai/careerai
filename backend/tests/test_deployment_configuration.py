"""Focused tests for deployment safeguards that do not contact a database."""

import json
from pathlib import Path


BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_railway_runs_migrations_before_starting_single_worker():
    config = json.loads((BACKEND_ROOT / "railway.json").read_text(encoding="utf-8"))
    deploy = config["deploy"]

    assert deploy["preDeployCommand"] == "alembic upgrade head"
    assert "--workers 1" in deploy["startCommand"]


def test_railway_commands_use_backend_working_directory_assumption():
    """The Railway config is located beside alembic.ini and the app package."""
    config_path = BACKEND_ROOT / "railway.json"
    assert (BACKEND_ROOT / "alembic.ini").exists()
    assert (BACKEND_ROOT / "alembic").is_dir()
    assert (BACKEND_ROOT / "app").is_dir()
    assert config_path.parent == BACKEND_ROOT
