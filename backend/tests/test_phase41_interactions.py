from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.routes.applications import create_application, update_application
from app.services.event_logger import (
    EVENT_APPLICATION_STATUS_CHANGED,
    EVENT_JOB_APPLIED,
    EVENT_JOB_SAVED,
)


def _user():
    return SimpleNamespace(id=7)


def _internship():
    return SimpleNamespace(id=12, is_active=True)


def _application(status="saved"):
    return SimpleNamespace(
        id=3,
        user_id=7,
        internship_id=12,
        status=status,
        applied_at=None,
        notes=None,
    )


def test_create_saved_logs_job_saved_only():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.side_effect = [_internship(), None]
    created = _application("saved")
    db.query.return_value.options.return_value.filter.return_value.first.return_value = created

    with patch("app.routes.applications.log_event") as log:
        create_application(SimpleNamespace(internship_id=12, status="saved", notes=None), db, _user())

    log.assert_called_once_with(
        EVENT_JOB_SAVED,
        user_id=7,
        internship_id=12,
        payload={"to_status": "saved"},
    )


def test_update_to_applied_logs_status_and_behavior_events():
    db = MagicMock()
    app = _application("saved")
    db.query.return_value.filter.return_value.first.side_effect = [app]
    db.query.return_value.options.return_value.filter.return_value.first.return_value = app

    with patch("app.routes.applications.log_event") as log:
        update_application(3, SimpleNamespace(status="applied", notes=None, applied_at=None), db, _user())

    assert app.status == "applied"
    assert [call.args[0] for call in log.call_args_list] == [
        EVENT_APPLICATION_STATUS_CHANGED,
        EVENT_JOB_APPLIED,
    ]
    assert log.call_args_list[1].kwargs["internship_id"] == 12


def test_repeated_update_to_same_status_logs_no_events():
    db = MagicMock()
    app = _application("applied")
    db.query.return_value.filter.return_value.first.side_effect = [app]
    db.query.return_value.options.return_value.filter.return_value.first.return_value = app

    with patch("app.routes.applications.log_event") as log:
        update_application(3, SimpleNamespace(status="applied", notes="updated", applied_at=None), db, _user())

    log.assert_not_called()
