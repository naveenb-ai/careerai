"""
app/routes/interactions.py

Phase 4 — interaction-event ingestion.

Single lightweight endpoint feeding the behavior loop. The frontend calls
POST /api/interactions/log on view / click / save / apply / dismiss; the row
lands in the SAME `interaction_events` table Phase 0 already uses (via the
existing best-effort `log_event`), and the recommendation engine's dismissal
exclusion + behavior vector read from that table.

Guarantees (per the Phase 4 contract):
  • Only the five canonical Phase 4 event types are accepted — anything else is
    rejected 422, never silently stored.
  • The internship must exist (404 otherwise) — we never log events against
    deleted/missing jobs.
  • user_id always comes from the verified bearer token, NEVER from the body
    (the schema forbids extra fields), so an event can only be recorded for the
    authenticated user.
  • No LLM, no heavy work — one existence check + one append-only insert.
  • Reuses event_logger.log_event exactly: best-effort, fire-and-forget, never
    raises into the request path (Phase 0 contract preserved).
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.internship import Internship
from app.schemas.interaction import InteractionLogRequest
from app.services.auth_service import AuthService
from app.services.event_logger import (
    EVENT_JOB_VIEWED,
    EVENT_JOB_CLICKED,
    EVENT_JOB_SAVED,
    EVENT_JOB_APPLIED,
    EVENT_JOB_DISMISSED,
    log_event,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/interactions", tags=["interactions"])
security = HTTPBearer()

# Whitelist of Phase 4 events. MUST equal the keys of
# behavior_service.EVENT_WEIGHTS — verify_phase4 asserts that so the two cannot
# drift apart. A dismissal here is what the engine's hard-exclusion query reads
# (event_type = 'job_dismissed'), so the endpoint is the single ingestion point
# for "never show me this job again".
_PHASE4_EVENT_TYPES = {
    EVENT_JOB_VIEWED,
    EVENT_JOB_CLICKED,
    EVENT_JOB_SAVED,
    EVENT_JOB_APPLIED,
    EVENT_JOB_DISMISSED,
}


@router.post("/log")
async def log_interaction(
    payload: InteractionLogRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
):
    """Record one user-internship interaction. Lightweight, no LLM."""
    try:
        user = AuthService.verify_token(db, credentials.credentials)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)
        ) from exc

    if payload.event_type not in _PHASE4_EVENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unsupported event_type '{payload.event_type}'. "
                   f"Allowed: {sorted(_PHASE4_EVENT_TYPES)}",
        )

    internship = db.get(Internship, payload.internship_id)
    if internship is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Internship not found.",
        )

    # Best-effort append-only write; uses its own session, never raises. For a
    # dismissal this is exactly the event the engine's exclusion query consumes.

    # Phase 4.1: forward optional exposure context in payload
    payload_dict = None
    if payload.session_id or payload.surfaced_rank is not None or payload.score_at_time is not None:
        payload_dict = {
            "session_id": payload.session_id,
            "surfaced_rank": payload.surfaced_rank,
            "score_at_time": payload.score_at_time,
        }

    log_event(payload.event_type, user_id=user.id, internship_id=payload.internship_id, payload=payload_dict)

    return {"status": "ok"}
