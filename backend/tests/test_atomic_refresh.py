"""
Tests for atomic recommendation refresh failure safety.

Verifies that when a recommendation refresh fails mid-way, the transaction
rolls back and previous recommendations remain intact.
"""

import pytest
from unittest.mock import MagicMock

from app.models.resume import Resume
from app.services.recommendation_engine import RecommendationEngine


class _ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar(self):
        return self.value

    def fetchall(self):
        return []


class _FakeQuery:
    def __init__(self, db, model):
        self.db = db
        self.model = model

    def filter(self, *_args, **_kwargs):
        return self

    def first(self):
        if self.model is Resume:
            return self.db.resume
        return None

    def all(self):
        return []

    def delete(self):
        previous_count = len(self.db.recommendations)
        self.db.recommendations.clear()
        return previous_count


class _FakeSavepoint:
    def __init__(self, db):
        self.db = db
        self.snapshot = list(db.recommendations)
        self.rollback_called = False

    def rollback(self):
        self.rollback_called = True
        self.db.recommendations[:] = self.snapshot


class _TransactionalFakeSession:
    """Small in-memory session double for rollback-preservation assertions.

    The repository has no isolated PostgreSQL test fixture, and the configured
    database is not safe to use from tests. This double models only the
    DELETE/INSERT/savepoint behavior under test; PostgreSQL integration remains
    a follow-up verification when a disposable test database is available.
    """

    def __init__(self, resume, existing_recommendations):
        self.resume = resume
        self.recommendations = list(existing_recommendations)
        self._behavior_rows = []
        self.savepoint = None
        self.outer_rollback_called = False
        self.commit_called = False

    def execute(self, *_args, **_kwargs):
        return _ScalarResult(True)

    def query(self, model, *columns):
        # BehaviorProfileBuilder issues a read before persistence. Return an
        # empty result object for that path while keeping Resume queries real.
        if columns:
            return MagicMock(all=lambda: self._behavior_rows)
        return _FakeQuery(self, model)

    def begin_nested(self):
        self.savepoint = _FakeSavepoint(self)
        return self.savepoint

    def add(self, _recommendation):
        # Simulate failure during the first INSERT after DELETE has run.
        raise RuntimeError("Database corruption during insert")

    def rollback(self):
        self.outer_rollback_called = True

    def commit(self):
        self.commit_called = True


class TestAtomicRefresh:
    """Test atomic refresh behavior and failure rollback."""

    def test_refresh_uses_savepoint_and_preserves_existing_recommendations(self):
        """A failure after DELETE restores the prior recommendation rows."""
        existing = ["old-recommendation-1", "old-recommendation-2"]
        db = _TransactionalFakeSession(
            resume=MagicMock(embedding=[0.1] * 384),
            existing_recommendations=existing,
        )
        engine = RecommendationEngine(db)

        internship = MagicMock(id=1, title="Python Intern", company="Example")
        internship.required_skills = ["python"]
        engine._fetch_top_internships_for_refresh = MagicMock(return_value=[internship])
        engine._fetch_embedding_similarities_batch = MagicMock(return_value={1: 0.9})
        engine._get_required_skills = MagicMock(return_value=["python"])
        engine.scoring_agent.score_match = MagicMock(return_value={
            "composite_score": 0.75,
            "skill_coverage": 0.80,
            "matched_skills": ["python"],
            "missing_skills": [],
            "signal_breakdown": {"semantic_similarity": 0.9},
        })

        with pytest.raises(RuntimeError, match="Database corruption during insert"):
            engine.refresh_for_user(user_id=123)

        assert db.savepoint.rollback_called is True
        assert db.recommendations == existing
        assert db.outer_rollback_called is True
        assert db.commit_called is False

    def test_commit_failure_rolls_back_outer_transaction(self):
        """A failed outer commit is rolled back and re-raised as a failure."""
        db = MagicMock()
        engine = RecommendationEngine(db)
        db.execute.return_value.scalar.return_value = True

        resume = MagicMock(embedding=[0.1] * 384)
        db.query.return_value.filter.return_value.first.return_value = resume
        engine._fetch_top_internships_for_refresh = MagicMock(return_value=[])
        engine._fetch_embedding_similarities_batch = MagicMock(return_value={})

        # The normal refresh path reaches begin_nested even when there are no
        # candidate rows, then commits the rebuild transaction.
        savepoint = MagicMock()
        db.begin_nested.return_value = savepoint
        db.commit.side_effect = RuntimeError("commit failed")

        with pytest.raises(RuntimeError, match="commit failed"):
            engine.refresh_for_user(user_id=123)

        savepoint.rollback.assert_not_called()
        db.commit.assert_called_once()
        db.rollback.assert_called_once()
