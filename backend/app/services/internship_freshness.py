"""Conservative availability checks for scraped internship links.

This service only retires a listing when the source provides strong evidence that
it is closed. Network failures, rate limits, bot blocks, and generic redirects
are inconclusive and leave the listing active.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import requests
from sqlalchemy.orm import Session

from app.models.internship import Internship

logger = logging.getLogger(__name__)

_CLOSED_MARKERS = (
    "applications are closed",
    "application closed",
    "no longer accepting applications",
    "no longer accepting responses",
    "this opportunity is closed",
    "this job is no longer available",
    "job is closed",
    "position has been filled",
    "opportunity has expired",
    "listing has expired",
    "applications have ended",
)


def _check_url(url: str) -> tuple[bool, str | None]:
    """Return (confirmed_closed, reason); never treat request failure as closed."""
    try:
        response = requests.get(
            url,
            timeout=12,
            allow_redirects=True,
            headers={"User-Agent": "CareerAI internship availability checker/1.0"},
        )
    except requests.RequestException:
        return False, None

    if response.status_code in (404, 410):
        return True, f"http_{response.status_code}"
    if response.status_code != 200:
        # 403/429/5xx and other non-success responses are not closure proof.
        return False, None

    body = (response.text or "").lower()
    if any(marker in body for marker in _CLOSED_MARKERS):
        return True, "page_closed_marker"
    return False, None


def retire_confirmed_closed_listings(
    db: Session,
    *,
    max_checks: int = 50,
    min_age_days: int = 2,
    recheck_after_hours: int = 24,
) -> int:
    """Check a bounded set of old active listings and soft-retire closed ones."""
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=min_age_days)
    checked_cutoff = now - timedelta(hours=recheck_after_hours)

    candidates = (
        db.query(Internship)
        .filter(
            Internship.is_active.is_(True),
            Internship.application_url.isnot(None),
            Internship.created_at <= cutoff,
            (
                Internship.last_checked_at.is_(None)
                | (Internship.last_checked_at < checked_cutoff)
            ),
        )
        .order_by(Internship.last_checked_at.asc().nullsfirst())
        .limit(max_checks)
        .all()
    )

    retired = 0
    for internship in candidates:
        internship.last_checked_at = now
        closed, reason = _check_url(internship.application_url)
        if closed:
            internship.is_active = False
            internship.closed_at = now
            internship.inactive_reason = reason or "source_closed"
            retired += 1
            logger.info(
                "internship.retired id=%d source=%s reason=%s",
                internship.id,
                internship.source,
                internship.inactive_reason,
            )

    if candidates:
        db.commit()
    return retired
