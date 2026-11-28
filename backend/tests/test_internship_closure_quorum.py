"""
tests/test_internship_closure_quorum.py

Verifies the quorum-based internship closure behaviour:
  - Reporting once does NOT close the listing.
  - Three distinct users reporting the same listing DOES close it.
  - A second report from the same user is a no-op (already_reported=True,
    count stays unchanged).

The test uses only unittest.mock — no real database or HTTP server needed.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

import pytest
from sqlalchemy.exc import IntegrityError

from app.routes.internships import report_closed_internship


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_user(uid: int = 1):
    return SimpleNamespace(id=uid)


def _make_internship(active: bool = True):
    obj = SimpleNamespace(
        id=42,
        is_active=active,
        closed_at=None,
        last_checked_at=None,
        inactive_reason=None,
    )
    return obj


def _make_db(internship, report_count: int, already_reported: bool = False):
    """Return a mock DB session configured for the given scenario."""
    db = MagicMock()

    # .query(Internship).filter(...).first() → our internship object
    db.query.return_value.filter.return_value.first.return_value = internship

    if already_reported:
        # flush() raises IntegrityError to simulate duplicate report
        db.flush.side_effect = IntegrityError("duplicate", {}, None)
    else:
        db.flush.side_effect = None  # successful insert

    # After the insert/rollback, count query returns report_count
    db.query.return_value.filter.return_value.count.return_value = report_count

    return db


def _make_credentials(token: str = "tok"):
    return SimpleNamespace(credentials=token)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_single_report_does_not_close_listing():
    """One report (count=1) is below the default quorum of 3 → listing stays active."""
    internship = _make_internship(active=True)
    db = _make_db(internship, report_count=1)

    with patch("app.routes.internships.AuthService.verify_token", return_value=_make_user(1)), \
         patch("app.routes.internships.settings") as mock_settings:
        mock_settings.REPORT_CLOSURE_QUORUM = 3

        result = await report_closed_internship(
            internship_id=42,
            credentials=_make_credentials(),
            db=db,
        )

    assert result["quorum_met"] is False
    assert result["report_count"] == 1
    assert result["already_reported"] is False
    # Listing must NOT have been deactivated
    assert internship.is_active is True
    assert internship.closed_at is None


@pytest.mark.asyncio
async def test_three_distinct_reports_close_listing():
    """Once count reaches the quorum threshold the listing is marked inactive."""
    internship = _make_internship(active=True)
    db = _make_db(internship, report_count=3)

    with patch("app.routes.internships.AuthService.verify_token", return_value=_make_user(3)), \
         patch("app.routes.internships.settings") as mock_settings:
        mock_settings.REPORT_CLOSURE_QUORUM = 3

        result = await report_closed_internship(
            internship_id=42,
            credentials=_make_credentials(),
            db=db,
        )

    assert result["quorum_met"] is True
    assert result["report_count"] == 3
    assert result["already_reported"] is False
    # Listing MUST have been deactivated
    assert internship.is_active is False
    assert internship.inactive_reason == "user_reported_closed"
    assert internship.closed_at is not None


@pytest.mark.asyncio
async def test_duplicate_report_from_same_user_is_noop():
    """
    If the same user reports again, the IntegrityError is swallowed and
    already_reported=True is returned; the count stays unchanged and the
    listing is not closed by the duplicate call alone.
    """
    internship = _make_internship(active=True)
    # already_reported triggers IntegrityError on flush → rollback → count still 1
    db = _make_db(internship, report_count=1, already_reported=True)

    with patch("app.routes.internships.AuthService.verify_token", return_value=_make_user(1)), \
         patch("app.routes.internships.settings") as mock_settings:
        mock_settings.REPORT_CLOSURE_QUORUM = 3

        result = await report_closed_internship(
            internship_id=42,
            credentials=_make_credentials(),
            db=db,
        )

    assert result["already_reported"] is True
    assert result["quorum_met"] is False
    # Count reflects actual DB state (only 1 distinct reporter)
    assert result["report_count"] == 1
    assert internship.is_active is True
