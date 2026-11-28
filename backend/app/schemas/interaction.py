"""
app/schemas/interaction.py

Phase 4 — interaction-logging request contract.

Deliberately minimal: the ONLY client-supplied fields are event_type and
internship_id. user_id is NEVER accepted from the client — it is always taken
from the verified bearer token, so a user cannot log an event on another user's
behalf (there is no field to smuggle one through, and `extra="forbid"` rejects
anything extra a client tries to add).

Phase 4.1 — optional exposure context fields (session_id, surfaced_rank,
score_at_time) are accepted to capture the recommendation context when the
event was triggered. These land in interaction_events.payload JSON column.
"""
from pydantic import BaseModel, ConfigDict, Field


class InteractionLogRequest(BaseModel):
    """Body for POST /api/interactions/log."""

    model_config = ConfigDict(extra="forbid")

    event_type: str = Field(..., min_length=1, max_length=50)
    internship_id: int

    # Phase 4.1 — optional exposure context (all nullable, never required)
    session_id: str | None = Field(default=None, max_length=64)
    surfaced_rank: int | None = Field(default=None, ge=1)
    score_at_time: float | None = Field(default=None, ge=0.0)
