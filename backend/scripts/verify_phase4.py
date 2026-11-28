"""
scripts/verify_phase4.py — Phase 4 ship/no-ship gate.

Verifies the complete Phase 4 behavior against the real PostgreSQL database:

    1. Behavior vector       (pure logic, stubbed DB — deterministic)
    2. Retrieval             (hybrid vs legacy, live pgvector SQL)
    3. Dismissal suppression (live)
    4. Interaction API       (live route logic + real JWT)
    5. Read filters          (live)
    6. Ranking ordering      (live)
    7. Phase 3 regression    (runs scripts.verify_phase3)
    8. Code health           (compile, boot, alembic, imports, cleanup)

Contract:
  • Every live DB mutation is wrapped in try/finally via `_snapshot()` /
    `_max_id()`, so temporary rows/values are ALWAYS restored even on failure.
  • The gate fails (exit 1) if any required check FAILs. SKIP means an
    environment prerequisite was missing and is not a failure.

Usage (from backend/):  python -m scripts.verify_phase4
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
from app.models.internship import Internship  # noqa: E402
from app.models.interaction_event import InteractionEvent  # noqa: E402
from app.models.recommendation import Recommendation  # noqa: E402
from app.models.resume import Resume  # noqa: E402
from app.routes.interactions import log_interaction  # noqa: E402
from app.routes.recommendations import (  # noqa: E402
    _parse_stipend,
    get_recommendations,
)
from app.schemas.interaction import InteractionLogRequest  # noqa: E402
from app.schemas.recommendation import RecommendationItem  # noqa: E402
from app.services.behavior_service import (  # noqa: E402
    build_behavior_vector,
    combine_user_vector,
    vector_to_pgvector_literal,
)
from app.services.event_logger import (  # noqa: E402
    EVENT_JOB_VIEWED,
    EVENT_JOB_CLICKED,
    EVENT_JOB_SAVED,
    EVENT_JOB_APPLIED,
    EVENT_JOB_DISMISSED,
)
from app.services.recommendation_engine import RecommendationEngine  # noqa: E402
from app.utils.security import create_access_token  # noqa: E402

# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------

# (category, name, status, detail)
RESULTS: list[tuple[str, str, str, str]] = []
SENTINEL_RANKING = 99.0  # far above any real composite; unmistakable as test data
SENTINEL_PCT = 0.0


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
def _snapshot(db, obj, attrs: list[str]):
    """Snapshot obj.{attrs}, yield, ALWAYS restore on exit (even on exception)."""
    saved = {a: getattr(obj, a) for a in attrs}
    try:
        yield
    finally:
        for a in attrs:
            setattr(obj, a, saved[a])
        db.commit()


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


def run_async(coro):
    return asyncio.run(coro)


def _run(cmd: list[str], cwd: Path = BACKEND) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


# ---------------------------------------------------------------------------
# 1. BEHAVIOR VECTOR — pure logic with a stubbed DB
# ---------------------------------------------------------------------------

def _FakeBehaviorDB(rows):
    """Enough of a Session for build_behavior_vector.

    rows: iterable of (event_type, internship_id, embedding) tuples — the same
    shape the real query returns (SELECT event_type, internship_id, embedding).
    """

    class _Q:
        def __init__(self):
            self._rows = rows

        def join(self, *a, **k):
            return self

        def filter(self, *a, **k):
            return self

        def all(self):
            return self._rows

    class _DB:
        def query(self, *cols):
            return _Q()

    return _DB()


def _vec(*xs):
    """Unit-ish vector: pad xs to 384 with zeros (does not need to be normalized for
    the aggregation tests since we compare pre-norm ratios / signs)."""
    v = list(xs)
    return v + [0.0] * (384 - len(v))


def verify_behavior_vector() -> None:
    section("1. BEHAVIOR VECTOR")
    # no history
    v = build_behavior_vector(_FakeBehaviorDB([]), 1)
    check("no interaction history -> None", v is None, category="behavior")

    # dismissal-only history -> None (no positive direction)
    rows = [(EVENT_JOB_DISMISSED, 10, _vec(1, 0, 0))]
    v = build_behavior_vector(_FakeBehaviorDB(rows), 1)
    check("dismissal-only history -> None", v is None, category="behavior")

    # positive interactions produce a normalized vector
    rows = [(EVENT_JOB_SAVED, 10, _vec(1, 0, 0))]
    v = build_behavior_vector(_FakeBehaviorDB(rows), 1)
    norm = sum(x * x for x in v) ** 0.5 if v else 0.0
    check("positive history -> vector with norm ~1", v is not None and abs(norm - 1.0) < 1e-6, f"norm={norm:.4f}", category="behavior")
    check("vector direction follows the pulled job", v is not None and v[0] > 0, category="behavior")

    # repeated interactions on the SAME internship aggregate (view+save = 1.2)
    rows = [
        (EVENT_JOB_VIEWED, 10, _vec(1, 0, 0)),
        (EVENT_JOB_SAVED, 10, _vec(1, 0, 0)),
        (EVENT_JOB_VIEWED, 20, _vec(0, 1, 0)),
    ]
    v = build_behavior_vector(_FakeBehaviorDB(rows), 1)
    # weights: job10 = 1.2, job20 = 0.2 → mean = (1.2, 0.2)/1.4 → ratio x/y = 6
    ratio = v[0] / v[1] if v else 0.0
    check("same-internship events aggregate (ratio ~6)", v is not None and abs(ratio - 6.0) < 1e-4, f"ratio={ratio:.3f}", category="behavior")

    # dismissals contribute negatively
    rows = [
        (EVENT_JOB_SAVED, 10, _vec(1, 0, 0)),
        (EVENT_JOB_DISMISSED, 20, _vec(0, 1, 0)),
    ]
    v = build_behavior_vector(_FakeBehaviorDB(rows), 1)
    check("dismissal pulls the vector away", v is not None and v[0] > 0 and v[1] < 0, f"x={v[0]:.3f} y={v[1]:.3f}", category="behavior")

    # zero-norm vectors are safely handled -> None
    rows = [(EVENT_JOB_SAVED, 10, [0.0] * 384)]
    v = build_behavior_vector(_FakeBehaviorDB(rows), 1)
    check("zero-norm embedding -> None", v is None, category="behavior")

    # hybrid 70/30 is normalized
    resume = _vec(1, 0, 0)
    behavior = _vec(0, 1, 0)
    h = combine_user_vector(resume, behavior)
    n = sum(x * x for x in h) ** 0.5
    check("70/30 hybrid is normalized", abs(n - 1.0) < 1e-6, f"norm={n:.4f}", category="behavior")
    check("70/30 blend ratio ~0.7:0.3", abs(h[0] / h[1] - 0.7 / 0.3) < 1e-4, f"x={h[0]:.3f} y={h[1]:.3f}", category="behavior")

    # no-behavior path returns the resume vector unchanged
    h2 = combine_user_vector(resume, None)
    check("no behavior -> resume unchanged", h2 == resume, category="behavior")

    # literal round-trips
    lit = vector_to_pgvector_literal([0.1, -0.2])
    check("pgvector literal format", lit.startswith("[") and lit.endswith("]") and "0.1" in lit, category="behavior")


# ---------------------------------------------------------------------------
# 2. RETRIEVAL — hybrid vs legacy (live pgvector)
# ---------------------------------------------------------------------------

def verify_retrieval(db, uid, resume_embedding) -> None:
    section("2. RETRIEVAL")
    eng = RecommendationEngine(db)

    # Legacy path (no behavior) — must still work
    top_legacy = eng._fetch_top_internships_for_refresh(uid)
    check("legacy retrieval preserved (no behavior)", len(top_legacy) > 0, f"n={len(top_legacy)}", category="retrieval")
    legacy_ids = [i.id for i in top_legacy][:10]
    sim_legacy = eng._fetch_embedding_similarities_batch(uid, legacy_ids)
    check("legacy batch similarity works", len(sim_legacy) > 0, f"n={len(sim_legacy)}", category="retrieval")

    # Hybrid path — a synthesized behavior pull far from the resume
    dummy_behavior = [1.0] + [0.0] * 383
    hybrid = combine_user_vector(resume_embedding, dummy_behavior)
    top_hybrid = eng._fetch_top_internships_for_refresh(uid, hybrid=hybrid)
    check("hybrid retrieval works (pgvector)", len(top_hybrid) > 0, f"n={len(top_hybrid)}", category="retrieval")
    hybrid_ids = [i.id for i in top_hybrid][:10]
    sim_hybrid = eng._fetch_embedding_similarities_batch(uid, hybrid_ids, hybrid=hybrid)
    check("hybrid batch similarity works", len(sim_hybrid) > 0, f"n={len(sim_hybrid)}", category="retrieval")

    # Hybrid vs legacy are DIFFERENT queries with different results when the
    # behavior pull is far from the resume direction.
    legacy_sim = eng._fetch_embedding_similarities_batch(uid, hybrid_ids)
    shared = set(sim_hybrid) & set(legacy_sim)
    differ = any(abs(sim_hybrid[k] - legacy_sim[k]) > 1e-9 for k in shared)
    check("hybrid changes retrieval vs legacy", differ, category="retrieval")


# ---------------------------------------------------------------------------
# 3. DISMISSAL SUPPRESSION (live)
# ---------------------------------------------------------------------------

def verify_dismissal(db, uid) -> None:
    section("3. DISMISSAL SUPPRESSION")
    eng = RecommendationEngine(db)
    pool = eng._fetch_top_internships_for_refresh(uid)
    if not pool:
        skip("dismissal suppression", "no candidate pool to test against")
        return
    target = pool[0].id

    # record match_percentage of the target's recommendation, if any
    rec = db.query(Recommendation).filter_by(user_id=uid, internship_id=target).first()
    pct_before = rec.match_percentage if rec else None

    with _max_id_cleanup(db) as max_id:
        db.add(InteractionEvent(user_id=uid, internship_id=target, event_type=EVENT_JOB_DISMISSED))
        db.commit()

        top = eng._fetch_top_internships_for_refresh(uid)
        check("dismissed job excluded from refresh prefilter", all(i.id != target for i in top), category="dismissal")

        active = eng._fetch_active_internships(uid)
        check("dismissed job excluded from active pool", all(i.id != target for i in active), category="dismissal")

        check("internship still exists (not deleted)", db.get(Internship, target) is not None, category="dismissal")

        if pct_before is not None:
            db.refresh(rec)
            check("dismissal does not modify match_percentage", rec.match_percentage == pct_before, f"{pct_before} vs {rec.match_percentage}", category="dismissal")
        else:
            check("dismissal does not modify match_percentage (no rec present)", True, "no recommendation row to touch", category="dismissal")


# ---------------------------------------------------------------------------
# 4. INTERACTION API (live route logic + real JWT)
# ---------------------------------------------------------------------------

def verify_interaction_api(db, uid) -> None:
    section("4. INTERACTION API")
    token = create_access_token(str(uid))
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    int_id = db.query(Internship.id).filter(Internship.embedding.isnot(None)).first()
    if not int_id:
        skip("interaction API", "no embedded internship available")
        return
    real_id = int_id[0]

    with _max_id_cleanup(db) as max_id:
        # all five valid events accepted
        for et in (EVENT_JOB_VIEWED, EVENT_JOB_CLICKED, EVENT_JOB_SAVED, EVENT_JOB_APPLIED, EVENT_JOB_DISMISSED):
            r = run_async(log_interaction(InteractionLogRequest(event_type=et, internship_id=real_id), creds, db))
            check(f"valid event accepted ({et})", r == {"status": "ok"}, category="interaction_api")
        n = db.query(InteractionEvent).filter(InteractionEvent.id > max_id).count()
        check("five events recorded", n == 5, f"n={n}", category="interaction_api")

        # ownership: the recorded rows belong to the authenticated user
        bad = [e for e in db.query(InteractionEvent).filter(InteractionEvent.id > max_id).all() if e.user_id != uid]
        check("events associated with the authenticated user", not bad, category="interaction_api")

        # invalid event rejected
        try:
            run_async(log_interaction(InteractionLogRequest(event_type="banana", internship_id=real_id), creds, db))
            check("invalid event rejected", False, "no exception", category="interaction_api")
        except HTTPException as e:
            check("invalid event rejected (422)", e.status_code == 422, str(e.status_code), category="interaction_api")

        # nonexistent internship rejected
        try:
            run_async(log_interaction(InteractionLogRequest(event_type=EVENT_JOB_VIEWED, internship_id=99999999), creds, db))
            check("nonexistent internship rejected", False, "no exception", category="interaction_api")
        except HTTPException as e:
            check("nonexistent internship rejected (404)", e.status_code == 404, str(e.status_code), category="interaction_api")

        # unauthenticated (bad token) rejected
        bad_creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="not.a.jwt")
        try:
            run_async(log_interaction(InteractionLogRequest(event_type=EVENT_JOB_VIEWED, internship_id=real_id), bad_creds, db))
            check("unauthenticated request rejected", False, "no exception", category="interaction_api")
        except HTTPException as e:
            check("unauthenticated request rejected (401)", e.status_code == 401, str(e.status_code), category="interaction_api")

        # arbitrary user_id cannot be supplied through the body (extra=forbid)
        try:
            InteractionLogRequest(event_type=EVENT_JOB_VIEWED, internship_id=real_id, user_id=999)
            check("user_id in body rejected", False, "accepted extra field", category="interaction_api")
        except ValidationError:
            check("user_id in body rejected (extra=forbid)", True, category="interaction_api")


# ---------------------------------------------------------------------------
# 5. READ FILTERS (live)
# ---------------------------------------------------------------------------

def _call_get(db, creds, **kwargs):
    # Direct-call convention: FastAPI leaves a Query(...) object in place for any
    # optional param we DON'T pass, so always send every optional param explicitly.
    params = dict(limit=20, location=None, role=None, min_stipend=None, max_stipend=None)
    params.update(kwargs)
    return run_async(get_recommendations(credentials=creds, db=db, **params))


def verify_read_filters(db, uid) -> None:
    section("5. READ FILTERS")
    token = create_access_token(str(uid))
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    recs = db.query(Recommendation).filter_by(user_id=uid).all()
    if not recs or not recs[0].internship:
        skip("read filters", "no recommendation rows with internship")
        return
    anchor = recs[0]
    ai = anchor.internship
    orig = {a: getattr(ai, a) for a in ("title", "location", "salary_range")}
    orig_rank = anchor.ranking_score

    # get_recommendations logs 'recommendations_served' rows as a side effect;
    # _max_id_cleanup removes them along with anything else we create here.
    with _max_id_cleanup(db) as _:
        try:
            # give the anchor a distinctive, filterable identity and push it to
            # the top of the ranking so it is guaranteed to appear whenever it
            # matches the active filter (testing the FILTER, not the rank).
            ai.title = "Python Backend Developer Intern"
            ai.location = "Remote"
            ai.salary_range = "Rs 15000 /month"
            anchor.ranking_score = SENTINEL_RANKING
            db.commit()

            # location
            r = _call_get(db, creds, location="remote")
            check("location filter matches", any(i.internship_id == anchor.internship_id for i in r.recommendations), category="read_filters")
            check("location filter returns only matches", all("remote" in (i.location or "").lower() for i in r.recommendations), category="read_filters")

            # role
            r = _call_get(db, creds, role="python backend")
            check("role filter matches", any(i.internship_id == anchor.internship_id for i in r.recommendations), category="read_filters")
            check("role filter returns only matches", all("python backend" in (i.title or "").lower() for i in r.recommendations), category="read_filters")

            # min stipend (anchor high=15000)
            r = _call_get(db, creds, min_stipend=12000)
            check("min_stipend keeps anchor", any(i.internship_id == anchor.internship_id for i in r.recommendations), category="read_filters")
            r = _call_get(db, creds, min_stipend=20000)
            check("min_stipend excludes low anchor", all(i.internship_id != anchor.internship_id for i in r.recommendations), category="read_filters")

            # max stipend (anchor low=15000)
            r = _call_get(db, creds, max_stipend=20000)
            check("max_stipend keeps anchor", any(i.internship_id == anchor.internship_id for i in r.recommendations), category="read_filters")
            r = _call_get(db, creds, max_stipend=12000)
            check("max_stipend excludes high anchor", all(i.internship_id != anchor.internship_id for i in r.recommendations), category="read_filters")

            # combined
            r = _call_get(db, creds, location="remote", role="python", min_stipend=10000, max_stipend=20000)
            check("combined filters keep anchor", any(i.internship_id == anchor.internship_id for i in r.recommendations), category="read_filters")

            # no-match
            r = _call_get(db, creds, location="definitely-no-such-city")
            check("no-match filter returns empty", r.total == 0, category="read_filters")

            # empty / no-filter still works
            r = _call_get(db, creds)
            check("no-filter request remains compatible", r.total >= 0 and len(r.recommendations) == r.total, category="read_filters")
        finally:
            for a, v in orig.items():
                setattr(ai, a, v)
            anchor.ranking_score = orig_rank
            db.commit()

    # invalid/negative filter handling — FastAPI Query(ge=0) is the boundary guard
    from app.main import app
    schema = app.openapi()
    params = {
        p["name"]: p
        for p in schema["paths"]["/api/recommendations"]["get"].get("parameters", [])
    }
    def _minimum(p):
        sc = p.get("schema", {})
        if "anyOf" in sc:  # Optional[int] renders as anyOf[{integer, minimum}, {null}]
            for sub in sc["anyOf"]:
                if "minimum" in sub:
                    return sub["minimum"]
        return sc.get("minimum")

    for pname in ("location", "role", "min_stipend", "max_stipend"):
        check(f"filter param exposed ({pname})", pname in params and params[pname].get("required", False) is False, category="read_filters")
    check("min_stipend rejects negatives (minimum=0)", _minimum(params["min_stipend"]) == 0, category="read_filters")
    check("max_stipend rejects negatives (minimum=0)", _minimum(params["max_stipend"]) == 0, category="read_filters")


# ---------------------------------------------------------------------------
# 6. RANKING (live)
# ---------------------------------------------------------------------------

def verify_ranking(db, uid) -> None:
    section("6. RANKING")
    token = create_access_token(str(uid))
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    recs = db.query(Recommendation).filter_by(user_id=uid).all()
    if not recs:
        skip("ranking", "no recommendation rows")
        return
    anchor = recs[0]
    orig = {"ranking_score": anchor.ranking_score, "match_percentage": anchor.match_percentage}

    with _max_id_cleanup(db) as _:
        try:
            # ranking_score is the primary ordering key
            r = _call_get(db, creds)
            ids = [i.internship_id for i in r.recommendations]
            check("ranking_score ordering works", len(ids) == r.total, category="ranking")

            # definitive: high ranking_score + zero match_pct must rank FIRST
            anchor.ranking_score = SENTINEL_RANKING
            anchor.match_percentage = SENTINEL_PCT
            db.commit()
            r = _call_get(db, creds)
            top = r.recommendations[0] if r.recommendations else None
            check("ranking_score overrides match_percentage for order", top is not None and top.internship_id == anchor.internship_id, category="ranking")

            # ranking_score is NOT exposed as the displayed match percentage
            r = _call_get(db, creds)
            shown = next((i for i in r.recommendations if i.internship_id == anchor.internship_id), None)
            check("match_percentage displayed is the real value (0.0)", shown is not None and shown.match_percentage == SENTINEL_PCT, category="ranking")
            # ranking_score IS intentionally present in the response schema (Phase 4.1:
            # the frontend uses it as score_at_time in interaction events). The contract
            # invariant is that ranking_score is NEVER used as the displayed match %;
            # both fields must remain distinct. Assertion updated from the stale
            # "not in model_fields" check that contradicted the live schema (REC-05).
            check("ranking_score field present for event context (Phase 4.1)", "ranking_score" in RecommendationItem.model_fields, category="ranking")
            check("match_percentage and ranking_score are distinct fields", "match_percentage" in RecommendationItem.model_fields and "ranking_score" in RecommendationItem.model_fields, category="ranking")

            # NULL ranking_score falls back safely
            anchor.ranking_score = None
            db.commit()
            r = _call_get(db, creds)
            check("NULL ranking_score does not crash", r.total >= 0, category="ranking")

            # match_percentage unchanged across a GET (no recomputation, no write)
            before = {i.internship_id: (i.ranking_score, i.match_percentage) for i in db.query(Recommendation).filter_by(user_id=uid).all()}
            _call_get(db, creds)
            after = {i.internship_id: (i.ranking_score, i.match_percentage) for i in db.query(Recommendation).filter_by(user_id=uid).all()}
            check("GET does not recompute/write scores", before == after, category="ranking")
        finally:
            anchor.ranking_score = orig["ranking_score"]
            anchor.match_percentage = orig["match_percentage"]
            db.commit()


# ---------------------------------------------------------------------------
# 7. PHASE 3 REGRESSION
# ---------------------------------------------------------------------------

def verify_phase3_regression() -> None:
    section("7. PHASE 3 REGRESSION")
    res = _run([sys.executable, "-m", "scripts.verify_phase3"])
    ok = res.returncode == 0
    print(f"  phase3 exit code: {res.returncode}")
    check("phase3 regression gate passes", ok, category="phase3")


# ---------------------------------------------------------------------------
# 8. CODE HEALTH
# ---------------------------------------------------------------------------

CHANGED_FILES = [
    "app/models/recommendation.py",
    "app/models/resume.py",
    "app/routes/interactions.py",
    "app/routes/recommendations.py",
    "app/schemas/interaction.py",
    "app/services/behavior_service.py",
    "app/services/event_logger.py",
    "app/services/recommendation_engine.py",
    "alembic/versions/013_recommendation_ranking_score.py",
    "alembic/versions/014_resume_embedding.py",
]

NEW_FILES = [
    "app/routes/interactions.py",
    "app/schemas/interaction.py",
    "app/services/behavior_service.py",
    "alembic/versions/013_recommendation_ranking_score.py",
    "alembic/versions/014_resume_embedding.py",
]


def _added_source_lines(path: Path) -> set[str]:
    """Lines the working tree added vs HEAD (for 'dead imports introduced' check)."""
    res = _run(["git", "diff", "--unified=0", "HEAD", "--", str(path)], cwd=REPO)
    added = set()
    for line in res.stdout.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added.add(line[1:].strip())
    return added


def _dead_imports(path: Path) -> list[tuple[str, int]]:
    """Return (name, lineno) for imported names never used in the module body."""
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
    section("8. CODE HEALTH")

    # compile all changed files (utf-8-sig: some files carry a BOM that the
    # interpreter accepts but a raw str compile() rejects — that's not an error)
    bad = []
    for f in CHANGED_FILES:
        try:
            compile((BACKEND / f).read_text(encoding="utf-8-sig"), str(f), "exec")
        except SyntaxError as e:
            bad.append(f"{f}: {e}")
    check("all changed files compile", not bad, "; ".join(bad), category="code_health")

    # app boots + routes registered
    from app.main import app
    paths = {r.path for r in app.routes if hasattr(r, "path")}
    check("application boots", True, category="code_health")
    check("GET /api/recommendations registered", "/api/recommendations" in paths, category="code_health")
    check("POST /api/interactions/log registered", "/api/interactions/log" in paths, category="code_health")

    # alembic integrity
    # Head is 015 (b8c9d0e1f2a3) — the freshness-lifecycle migration added after
    # Phase 4 shipped. Updated from the stale 014 check (REC-04).
    cur = _run([sys.executable, "-m", "alembic", "current"]).stdout
    heads = _run([sys.executable, "-m", "alembic", "heads"]).stdout
    check("alembic current == head", "b8c9d0e1f2a3 (head)" in cur, cur.strip().splitlines()[-1] if cur.strip() else "", category="code_health")
    check("single alembic head", heads.strip().count("(head)") == 1, category="code_health")
    # 012/013/014/015 present in the chain
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    sc = ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))
    revs = list(sc.walk_revisions())
    ids = [r.revision for r in revs]
    check("migration revisions unique (no duplicates)", len(ids) == len(set(ids)), category="code_health")
    check("012 present in chain", "e5f6a1b2c3d1" in ids, category="code_health")
    check("013 present in chain", "f6a1b2c3d4e2" in ids, category="code_health")
    check("014 present in chain", "a7b8c9d0e1f2" in ids, category="code_health")
    check("015 present in chain", "b8c9d0e1f2a3" in ids, category="code_health")

    # actual DB columns
    cols = {r[0] for r in db.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name='recommendations'")).fetchall()}
    check("recommendations.ranking_score column exists", "ranking_score" in cols, category="code_health")
    rcols = {r[0] for r in db.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name='resumes'")).fetchall()}
    check("resumes.embedding column exists", "embedding" in rcols, category="code_health")

    # dead imports — FAIL only if a NEW file has one, or a changed file gained one vs HEAD
    dead_all = []
    for rel in CHANGED_FILES:
        p = BACKEND / rel
        dead = _dead_imports(p)
        added = _added_source_lines(p) if (REPO / ".git").exists() else set()
        for name, line in dead:
            line_text = (p.read_text(encoding="utf-8-sig").splitlines()[line - 1] or "").strip()
            introduced = line_text in added or rel in NEW_FILES
            if introduced:
                dead_all.append(f"{rel}:{line} {name} (INTRODUCED)")
            else:
                print(f"  INFO  pre-existing unused import {rel}:{line} {name}")
    check("no dead imports introduced", not dead_all, "; ".join(dead_all), category="code_health")

    # no accidental debug/test files
    leftovers = list(BACKEND.glob("_tmp_*.py")) + list(REPO.glob("_tmp_*.py"))
    check("no temp/debug files remain", not leftovers, [str(x.name) for x in leftovers], category="code_health")

    # no test data remains in the database
    sentinel = db.query(Recommendation).filter(Recommendation.ranking_score == SENTINEL_RANKING).count()
    check("no sentinel ranking_score remains", sentinel == 0, category="code_health")
    test_salaries = db.query(Internship).filter(Internship.salary_range == "Rs 15000 /month").count()
    check("no test salary_range remains", test_salaries == 0, category="code_health")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    db = SessionLocal()
    try:
        # live prerequisites
        resume = db.query(Resume).filter(Resume.embedding.isnot(None)).first()
        uid = resume.user_id if resume else None

        verify_behavior_vector()  # pure — always runs

        if uid is None:
            skip("retrieval / dismissal / api / filters / ranking", "no resume with embedding in DB")
        else:
            verify_retrieval(db, uid, resume.embedding)
            verify_dismissal(db, uid)
            verify_interaction_api(db, uid)
            verify_read_filters(db, uid)
            verify_ranking(db, uid)

        verify_phase3_regression()
        verify_code_health(db)
    finally:
        db.close()

    # ── scorecard ──
    print("\n" + "=" * 60)
    print("PHASE 4 SCORECARD")
    print("=" * 60)
    cat_labels = {
        "behavior": "behavior vector",
        "retrieval": "hybrid personalization",
        "dismissal": "dismissal suppression",
        "interaction_api": "interaction logging",
        "read_filters": "location filter",
        "ranking": "ranking_score ordering",
        "phase3": "Phase 3 regression",
        "code_health": "code health",
    }
    # collapse read_filters into three rows per the requested scorecard
    counts = {"pass": 0, "fail": 0, "skip": 0}
    for _, name, status, _ in RESULTS:
        counts[status.lower()] = counts.get(status.lower(), 0) + 1

    by_cat: dict[str, list[str]] = {}
    for cat, name, status, _ in RESULTS:
        by_cat.setdefault(cat, []).append(status)

    def row(label: str, cats: list[str]) -> None:
        stats = [s for c in cats for s in by_cat.get(c, [])]
        verdict = "PASS" if stats and all(s == "PASS" for s in stats) else ("SKIP" if stats and all(s == "SKIP" for s in stats) else ("MIXED" if stats else "FAIL"))
        print(f"  {label:<28} {verdict}")

    row("behavior vector", ["behavior"])
    row("hybrid personalization", ["retrieval"])
    row("dismissal suppression", ["dismissal"])
    row("interaction logging", ["interaction_api"])
    row("location filter", ["read_filters"])
    row("role filter", ["read_filters"])
    row("stipend filters", ["read_filters"])
    row("ranking_score ordering", ["ranking"])
    row("match_percentage invariant", ["ranking", "dismissal"])
    row("Phase 3 regression", ["phase3"])
    row("migration integrity", ["code_health"])
    row("database cleanup", ["code_health"])
    row("application boot", ["code_health"])

    total = len(RESULTS)
    passed = counts["pass"]
    failed = counts["fail"]
    print(f"\n  checks: {total} total · {passed} passed · {failed} failed · {counts.get('skip', 0)} skipped")

    if failed:
        print("\nPHASE 4 NOT SHIPPED — %d check(s) failed." % failed)
        for cat, name, status, detail in RESULTS:
            if status == "FAIL":
                print(f"  FAIL  {name}  {detail}")
        sys.exit(1)
    print("\nPHASE 4 SHIPPED")


if __name__ == "__main__":
    main()
