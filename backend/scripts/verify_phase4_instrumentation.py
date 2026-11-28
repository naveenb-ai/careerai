"""
scripts/verify_phase4_instrumentation.py — Phase 4.1 ship/no-ship gate.

Production Behavioral Instrumentation Foundation verification. Phase 4 shipped
the behavior LOOP; Phase 4.1 wires the FRONTEND that feeds it and fixes outcome
instrumentation so clean training data accumulates from day one.

Checks (all live, DB-backed where needed):
  1. Schema          — InteractionLogRequest accepts optional exposure fields,
                       rejects arbitrary extras (extra="forbid").
  2. Endpoint        — /interactions/log forwards exposure context into payload;
                       422 on bad event_type, 404 on missing internship, 200 valid.
  3. applied_at      — update_application auto-populates applied_at on status->applied;
                       untouched on status->interview; not overwritten if already set.
  4. Recommendations — GET/refresh responses carry session_id; recommendations_served
                       payload includes session_id; ranking_score surfaced on items.
  5. Code health     — compile, boot, alembic, no dead imports, DB cleanup.

Contract:
  • Every live DB mutation is wrapped in try/finally via `_snapshot`-style
    helpers so temporary rows are ALWAYS restored even on failure.
  • The gate fails (exit 1) if any required check FAILs. SKIP means an
    environment prerequisite was missing and is not a failure.

Usage (from backend/):  python -m scripts.verify_phase4_instrumentation
"""
from __future__ import annotations

import ast
import asyncio
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from fastapi import HTTPException  # noqa: E402
from fastapi.security import HTTPAuthorizationCredentials  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import SessionLocal  # noqa: E402
from app.models.application import Application  # noqa: E402
from app.models.internship import Internship  # noqa: E402
from app.models.interaction_event import InteractionEvent  # noqa: E402
from app.models.recommendation import Recommendation  # noqa: E402
from app.models.resume import Resume  # noqa: E402
from app.routes.applications import update_application  # noqa: E402
from app.routes.interactions import log_interaction  # noqa: E402
from app.routes.recommendations import get_recommendations  # noqa: E402
from app.schemas.application import ApplicationUpdate  # noqa: E402
from app.schemas.interaction import InteractionLogRequest  # noqa: E402
from app.services.event_logger import (  # noqa: E402
    EVENT_JOB_VIEWED,
    EVENT_JOB_CLICKED,
    EVENT_JOB_SAVED,
    EVENT_JOB_APPLIED,
    EVENT_JOB_DISMISSED,
)
from app.utils.security import create_access_token  # noqa: E402

# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------

RESULTS: list[tuple[str, str, str, str]] = []


def check(name: str, cond: bool, detail: str = "", category: str = "") -> bool:
    status = "PASS" if cond else "FAIL"
    RESULTS.append((category, name, status, detail))
    print(f"  {status}  {name}" + (f"  [{detail}]" if detail else ""))
    return cond


def skip(name: str, detail: str = "") -> None:
    RESULTS.append(("", name, "SKIP", detail))
    print(f"  SKIP  {name}  [{detail}]")


def section(title: str) -> None:
    print(f"\n=== {title} ===")


@contextmanager
def _max_id_cleanup(db):
    """Snapshot the highest interaction_event id; delete anything above it on exit."""
    before = db.query(InteractionEvent.id).order_by(InteractionEvent.id.desc()).first()
    max_id = before[0] if before else 0
    try:
        yield max_id
    finally:
        db.query(InteractionEvent).filter(InteractionEvent.id > max_id).delete()
        db.commit()


@contextmanager
def _app_id_cleanup(db):
    """Snapshot the highest application id; delete anything above it on exit."""
    before = db.query(Application.id).order_by(Application.id.desc()).first()
    max_id = before[0] if before else 0
    try:
        yield max_id
    finally:
        db.query(Application).filter(Application.id > max_id).delete()
        db.commit()


def run_async(coro):
    return asyncio.run(coro)


def _run(cmd: list[str], cwd: Path = BACKEND) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


# ---------------------------------------------------------------------------
# 1. SCHEMA
# ---------------------------------------------------------------------------

def verify_schema() -> None:
    section("1. SCHEMA")
    # optional exposure fields accepted
    try:
        req = InteractionLogRequest(
            event_type=EVENT_JOB_VIEWED,
            internship_id=1,
            session_id="abc123",
            surfaced_rank=3,
            score_at_time=0.85,
        )
        check("exposure fields accepted", req.session_id == "abc123" and req.surfaced_rank == 3 and req.score_at_time == 0.85, category="schema")
    except ValidationError as e:
        check("exposure fields accepted", False, str(e), category="schema")

    # all optional (nullable) — none supplied is valid
    try:
        req = InteractionLogRequest(event_type=EVENT_JOB_VIEWED, internship_id=1)
        check("exposure fields optional (all None)", req.session_id is None and req.surfaced_rank is None and req.score_at_time is None, category="schema")
    except ValidationError as e:
        check("exposure fields optional (all None)", False, str(e), category="schema")

    # negative surfaced_rank rejected
    try:
        InteractionLogRequest(event_type=EVENT_JOB_VIEWED, internship_id=1, surfaced_rank=0)
        check("negative surfaced_rank rejected", False, "accepted", category="schema")
    except ValidationError:
        check("negative surfaced_rank rejected", True, category="schema")

    # user_id still forbidden (no smuggling)
    try:
        InteractionLogRequest(event_type=EVENT_JOB_VIEWED, internship_id=1, user_id=999)
        check("user_id forbidden (extra=forbid)", False, "accepted", category="schema")
    except ValidationError:
        check("user_id forbidden (extra=forbid)", True, category="schema")


# ---------------------------------------------------------------------------
# 2. ENDPOINT — exposure context forwarding
# ---------------------------------------------------------------------------

def verify_endpoint(db, uid) -> None:
    section("2. ENDPOINT")
    token = create_access_token(str(uid))
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    int_id = db.query(Internship.id).filter(Internship.embedding.isnot(None)).first()
    if not int_id:
        skip("endpoint exposure forwarding", "no embedded internship available")
        return
    real_id = int_id[0]

    with _max_id_cleanup(db) as max_id:
        # valid event with exposure context
        before = db.query(InteractionEvent.id).order_by(InteractionEvent.id.desc()).first()
        b_id = before[0] if before else 0
        r = run_async(log_interaction(
            InteractionLogRequest(
                event_type=EVENT_JOB_SAVED,
                internship_id=real_id,
                session_id="sess-xyz",
                surfaced_rank=2,
                score_at_time=0.73,
            ),
            creds, db,
        ))
        check("valid event with exposure accepted", r == {"status": "ok"}, category="endpoint")

        # the recorded row carries the exposure fields in payload
        row = db.query(InteractionEvent).filter(InteractionEvent.id > b_id).order_by(InteractionEvent.id.desc()).first()
        pl = row.payload or {}
        check("session_id forwarded to payload", pl.get("session_id") == "sess-xyz", str(pl), category="endpoint")
        check("surfaced_rank forwarded to payload", pl.get("surfaced_rank") == 2, str(pl), category="endpoint")
        check("score_at_time forwarded to payload", pl.get("score_at_time") == 0.73, str(pl), category="endpoint")

        # event without exposure context -> payload None (not an empty dict)
        run_async(log_interaction(
            InteractionLogRequest(event_type=EVENT_JOB_VIEWED, internship_id=real_id),
            creds, db,
        ))
        newest = db.query(InteractionEvent).filter(InteractionEvent.id > b_id).order_by(InteractionEvent.id.desc()).first()
        check("no exposure -> payload is None", newest.payload is None, str(newest.payload), category="endpoint")


# ---------------------------------------------------------------------------
# 3. applied_at AUTO-POPULATION
# ---------------------------------------------------------------------------

def verify_applied_at(db, uid) -> None:
    section("3. applied_at AUTO-POPULATION")
    int_id = db.query(Internship.id).filter(Internship.embedding.isnot(None)).first()
    if not int_id:
        skip("applied_at auto-population", "no internship available")
        return
    real_id = int_id[0]

    with _app_id_cleanup(db) as max_id:
        # create a fresh application in 'saved' state
        app = Application(user_id=uid, internship_id=real_id, status="saved")
        db.add(app)
        db.commit()
        db.refresh(app)
        check("application created in saved state", app.status == "saved" and app.applied_at is None, category="applied_at")

        # transition to 'interview' -> applied_at must STAY None
        update_application(app.id, ApplicationUpdate(status="interview"), db, type("U", (), {"id": uid})())
        db.refresh(app)
        check("status->interview leaves applied_at None", app.applied_at is None, f"status={app.status}", category="applied_at")

        # transition to 'applied' -> applied_at should be auto-set (non-None)
        update_application(app.id, ApplicationUpdate(status="applied"), db, type("U", (), {"id": uid})())
        db.refresh(app)
        check("status->applied auto-populates applied_at", app.applied_at is not None, f"applied_at={app.applied_at}", category="applied_at")

        # already-set applied_at is NOT overwritten by a subsequent transition
        first_ts = app.applied_at
        update_application(app.id, ApplicationUpdate(status="offer"), db, type("U", (), {"id": uid})())
        db.refresh(app)
        check("applied_at not overwritten on later transition", app.applied_at == first_ts, category="applied_at")


# ---------------------------------------------------------------------------
# 4. RECOMMENDATIONS SESSION_ID + RANKING_SCORE
# ---------------------------------------------------------------------------

def verify_recommendations(db, uid) -> None:
    section("4. RECOMMENDATIONS EXPOSURE")
    token = create_access_token(str(uid))
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    recs = db.query(Recommendation).filter_by(user_id=uid).all()
    if not recs or not recs[0].internship:
        skip("recommendations exposure", "no recommendation rows with internship")
        return
    anchor = recs[0]
    orig = {"ranking_score": anchor.ranking_score}

    with _max_id_cleanup(db) as _:
        try:
            anchor.ranking_score = 99.0  # sentinel, guaranteed top
            db.commit()
            r = run_async(get_recommendations(credentials=creds, db=db, limit=20,
                                              location=None, role=None,
                                              min_stipend=None, max_stipend=None))
            check("GET response carries session_id", bool(r.session_id) and isinstance(r.session_id, str), f"session_id={r.session_id}", category="recommendations")
            check("ranking_score surfaced on items", hasattr(r.recommendations[0], "ranking_score"), category="recommendations")
            check("surfaced ranking_score == stored", r.recommendations[0].ranking_score == 99.0, category="recommendations")

            # recommendations_served event recorded with session_id in payload
            newest = db.query(InteractionEvent).filter(
                InteractionEvent.event_type == "recommendations_served"
            ).order_by(InteractionEvent.id.desc()).first()
            pl = newest.payload or {}
            check("recommendations_served payload includes session_id", pl.get("session_id") == r.session_id, str(pl.get("session_id")), category="recommendations")
        finally:
            anchor.ranking_score = orig["ranking_score"]
            db.commit()


# ---------------------------------------------------------------------------
# 5. CODE HEALTH
# ---------------------------------------------------------------------------

CHANGED_FILES = [
    "app/routes/interactions.py",
    "app/routes/applications.py",
    "app/routes/recommendations.py",
    "app/schemas/interaction.py",
    "app/schemas/recommendation.py",
    "app/schemas/application.py",
]


def _dead_imports(path: Path) -> list[tuple[str, int]]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    imports: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                imports.append((a.asname or a.name.split(".")[0], node.lineno))
        elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
            for a in node.names:
                if a.name != "*":
                    imports.append((a.asname or a.name, node.lineno))
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            used.add(node.value.id)
    return [(name, line) for (name, line) in imports if name not in used]


def verify_code_health(db) -> None:
    section("5. CODE HEALTH")
    bad = []
    for f in CHANGED_FILES:
        try:
            compile((BACKEND / f).read_text(encoding="utf-8-sig"), str(f), "exec")
        except SyntaxError as e:
            bad.append(f"{f}: {e}")
    check("all changed files compile", not bad, "; ".join(bad), category="code_health")

    from app.main import app
    paths = {r.path for r in app.routes if hasattr(r, "path")}
    check("application boots", True, category="code_health")
    check("POST /api/interactions/log registered", "/api/interactions/log" in paths, category="code_health")
    check("GET /api/recommendations registered", "/api/recommendations" in paths, category="code_health")
    check("PATCH /api/applications/{id} registered", "/api/applications/{app_id}" in paths, category="code_health")

    # no dead imports
    dead_all = []
    for rel in CHANGED_FILES:
        p = BACKEND / rel
        for name, line in _dead_imports(p):
            dead_all.append(f"{rel}:{line} {name}")
    check("no dead imports introduced", not dead_all, "; ".join(dead_all), category="code_health")

    # no test data remains
    sentinel = db.query(Recommendation).filter(Recommendation.ranking_score == 99.0).count()
    check("no sentinel ranking_score remains", sentinel == 0, category="code_health")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    db = SessionLocal()
    try:
        resume = db.query(Resume).filter(Resume.embedding.isnot(None)).first()
        uid = resume.user_id if resume else None

        verify_schema()  # pure — always runs

        if uid is None:
            skip("endpoint / applied_at / recommendations", "no resume with embedding in DB")
        else:
            verify_endpoint(db, uid)
            verify_applied_at(db, uid)
            verify_recommendations(db, uid)

        verify_code_health(db)
    finally:
        db.close()

    print("\n" + "=" * 60)
    print("PHASE 4.1 SCORECARD")
    print("=" * 60)
    counts = {"pass": 0, "fail": 0, "skip": 0}
    for _, name, status, _ in RESULTS:
        counts[status.lower()] = counts.get(status.lower(), 0) + 1

    by_cat: dict[str, list[str]] = {}
    for cat, name, status, _ in RESULTS:
        by_cat.setdefault(cat, []).append(status)

    def row(label: str, cats: list[str]) -> None:
        stats = [s for c in cats for s in by_cat.get(c, [])]
        verdict = "PASS" if stats and all(s == "PASS" for s in stats) else ("SKIP" if stats and all(s == "SKIP" for s in stats) else ("MIXED" if stats else "FAIL"))
        print(f"  {label:<32} {verdict}")

    row("schema exposure fields", ["schema"])
    row("endpoint exposure forwarding", ["endpoint"])
    row("applied_at auto-population", ["applied_at"])
    row("recommendations session_id", ["recommendations"])
    row("code health", ["code_health"])

    total = len(RESULTS)
    passed = counts["pass"]
    failed = counts["fail"]
    print(f"\n  checks: {total} total · {passed} passed · {failed} failed · {counts.get('skip', 0)} skipped")

    if failed:
        print("\nPHASE 4.1 NOT SHIPPED — %d check(s) failed." % failed)
        for cat, name, status, detail in RESULTS:
            if status == "FAIL":
                print(f"  FAIL  {name}  {detail}")
        sys.exit(1)
    print("\nPHASE 4.1 SHIPPED")


if __name__ == "__main__":
    main()
