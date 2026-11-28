"""add version column to resume_analyses

Revision ID: b7c8d9e0f1a2
Revises: a7b8c9d0e1f2
Create Date: 2026-11-28
"""

revision = 'b7c8d9e0f1a2'
down_revision = 'a7b8c9d0e1f2'
branch_labels = None
depends_on = None

from alembic import op


def upgrade():
    op.execute(
        "ALTER TABLE resume_analyses "
        "ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1"
    )


def downgrade():
    op.execute("ALTER TABLE resume_analyses DROP COLUMN IF EXISTS version")
