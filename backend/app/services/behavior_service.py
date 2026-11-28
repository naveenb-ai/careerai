"""
app/services/behavior_service.py

Phase 4 — Behavior vector + hybrid user vector.

The rule that makes this cheap: job embeddings are ALREADY in the DB (384-dim,
all-MiniLM-L6-v2, L2-normalized — so cosine similarity == dot product). The
behavior vector is therefore a weighted average of STORED vectors, which costs
one indexed query + numpy — never a model call. It is built once per REFRESH
(on-demand), never per request.

Pipeline:
    interaction_events → weighted job-embedding average → hybrid user vector
    final_user_vector = normalize(0.7 * resume + 0.3 * behavior)

Invariants:
  • The behavior vector only ever influences RETRIEVAL + RANKING (the semantic
    similarity signal inside the composite). It never touches match_percentage
    (weighted skill coverage) — the number a user sees.
  • No positive signal → build_behavior_vector returns None, and callers fall
    back to resume-only matching (identical to pre-Phase-4 behavior).
  • Dismissals pull the vector AWAY (signed weight) — soft "similar jobs"
    suppression in vector space. Hard suppression (job never appears) is done
    separately by the engine's NOT-IN filter, so the two never conflict.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
from sqlalchemy.orm import Session

from app.models.interaction_event import InteractionEvent
from app.models.internship import Internship
from app.services.event_logger import (
    EVENT_JOB_VIEWED,
    EVENT_JOB_CLICKED,
    EVENT_JOB_SAVED,
    EVENT_JOB_APPLIED,
    EVENT_JOB_DISMISSED,
)

# ---------------------------------------------------------------------------
# Canonical event weights (view < click < save < apply; dismiss pulls away).
# Additive per internship: view + save on the same job compounds to 1.2, so a
# saved-and-viewed job reads as a stronger pull than a bare view. Keys are the
# canonical event names from event_logger — never string literals.
# ---------------------------------------------------------------------------
EVENT_WEIGHTS: dict[str, float] = {
    EVENT_JOB_VIEWED:     0.2,
    EVENT_JOB_CLICKED:    0.5,
    EVENT_JOB_SAVED:      1.0,
    EVENT_JOB_APPLIED:    1.5,
    EVENT_JOB_DISMISSED: -1.0,
}

# Hybrid blend — the single source of truth for the 70/30 split.
HYBRID_RESUME_WEIGHT: float = 0.7
HYBRID_BEHAVIOR_WEIGHT: float = 0.3

# No positive signal (views/saves/applies) → no behavior vector at all.
# A user who only ever dismissed things has expressed an aversion, not a
# preference direction; hard suppression handles the aversion instead.
MIN_POSITIVE_WEIGHT: float = 0.0


def build_behavior_vector(db: Session, user_id: int) -> Optional[list[float]]:
    """
    Weighted average of the user's interacted internship embeddings.

    One query over interaction_events → internships (embeddings already stored).
    Per-internship weights are summed across event types, then the signed
    weighted mean is L2-normalized. Returns None when there is no positive
    signal (callers fall back to resume-only matching).
    """
    rows = (
        db.query(
            InteractionEvent.event_type,
            InteractionEvent.internship_id,
            Internship.embedding,
        )
        .join(Internship, Internship.id == InteractionEvent.internship_id)
        .filter(
            InteractionEvent.user_id == user_id,
            InteractionEvent.event_type.in_(list(EVENT_WEIGHTS)),
            InteractionEvent.internship_id.isnot(None),
            Internship.embedding.isnot(None),
        )
        .all()
    )
    if not rows:
        return None

    # Aggregate per internship so one saved-and-viewed job is a single stronger
    # pull, not two pulls of the same vector (avoids overweighting one job).
    weights: dict[int, float] = {}
    vecs: dict[int, list[float]] = {}
    for event_type, internship_id, embedding in rows:
        weights[internship_id] = weights.get(internship_id, 0.0) + EVENT_WEIGHTS[event_type]
        vecs[internship_id] = embedding

    pos_total = sum(max(0.0, w) for w in weights.values())
    if pos_total <= MIN_POSITIVE_WEIGHT:
        return None  # dismissal-only history → no preference direction

    # Dimension from the first stored embedding (all 384 for this model).
    dim = len(next(iter(vecs.values())))
    raw = np.zeros(dim)
    mag = 0.0
    for internship_id, w in weights.items():
        raw += w * np.asarray(vecs[internship_id], dtype=float)
        mag += abs(w)
    if mag <= 0.0:
        return None

    # Volume-insensitive: a 100-view power user isn't biased vs a 3-signal user.
    raw /= mag
    norm = float(np.linalg.norm(raw))
    if norm <= 0.0:
        return None
    return (raw / norm).tolist()


def combine_user_vector(
    resume_embedding: list[float],
    behavior_vector: Optional[list[float]],
    *,
    resume_weight: float = HYBRID_RESUME_WEIGHT,
    behavior_weight: float = HYBRID_BEHAVIOR_WEIGHT,
) -> list[float]:
    """
    final_user_vector = normalize(0.7 * resume + 0.3 * behavior).

    No behavior vector → resume embedding returned unchanged (normalized as-is;
    it is already L2-normalized at embed time). The blend is re-normalized so it
    stays a unit vector and pgvector cosine behaves identically to today.
    """
    resume = np.asarray(resume_embedding, dtype=float)
    if not behavior_vector:
        return resume.tolist()
    behavior = np.asarray(behavior_vector, dtype=float)
    hybrid = resume_weight * resume + behavior_weight * behavior
    norm = float(np.linalg.norm(hybrid))
    if norm <= 0.0:
        return resume.tolist()
    return (hybrid / norm).tolist()


def vector_to_pgvector_literal(vec: list[float]) -> str:
    """
    Format a float vector as pgvector's text literal: '[0.1,0.2,...]'.

    Used to inject the hybrid vector into raw `<=>` (cosine distance) queries.
    Safe: the floats come from our own embedding pipeline, never from user
    input, so there is no injection surface.
    """
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"
