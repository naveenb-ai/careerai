"""add internship freshness lifecycle metadata

Soft-retired listings remain available for historical applications and audit,
but are excluded from new recommendations and application actions.

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-10-21
"""

revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None

from alembic import op


def upgrade():
    op.execute(
        "ALTER TABLE internships "
        "ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ"
    )
    op.execute(
        "ALTER TABLE internships "
        "ADD COLUMN IF NOT EXISTS last_checked_at TIMESTAMPTZ"
    )
    op.execute(
        "ALTER TABLE internships "
        "ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ"
    )
    op.execute(
        "ALTER TABLE internships "
        "ADD COLUMN IF NOT EXISTS inactive_reason VARCHAR(100)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_internships_active_checked "
        "ON internships (is_active, last_checked_at)"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS idx_internships_active_checked")
    op.execute("ALTER TABLE internships DROP COLUMN IF EXISTS inactive_reason")
    op.execute("ALTER TABLE internships DROP COLUMN IF EXISTS closed_at")
    op.execute("ALTER TABLE internships DROP COLUMN IF EXISTS last_checked_at")
    op.execute("ALTER TABLE internships DROP COLUMN IF EXISTS last_seen_at")
