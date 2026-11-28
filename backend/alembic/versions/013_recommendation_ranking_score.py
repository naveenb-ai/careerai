"""add ranking_score to recommendations (Phase 4)

Additive, non-invasive. Persists the engine's composite ordering key so the
read path can order by it instead of re-sorting by match_percentage (which
silently discarded the behavior-aware ranking the engine computed).

The column is nullable and defaults to 0 for pre-existing rows; the read path
uses COALESCE(ranking_score, match_percentage / 100.0) until the next refresh
rewrites every row. Additive only — no existing column is altered.

Revision ID: f6a1b2c3d4e2
Revises: e5f6a1b2c3d1
Create Date: 2026-08-10
"""

revision = 'f6a1b2c3d4e2'
down_revision = 'e5f6a1b2c3d1'
branch_labels = None
depends_on = None

from alembic import op


def upgrade():
    op.execute(
        "ALTER TABLE recommendations "
        "ADD COLUMN IF NOT EXISTS ranking_score FLOAT"
    )


def downgrade():
    op.execute("ALTER TABLE recommendations DROP COLUMN IF EXISTS ranking_score")
