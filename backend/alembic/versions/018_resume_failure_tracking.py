"""add processing_failed and failure_detail to resumes

Revision ID: 018_resume_failure_tracking
Revises: b7c8d9e0f1a2
Create Date: 2026-11-29
"""

revision = '018_resume_failure_tracking'
down_revision = 'b7c8d9e0f1a2'
branch_labels = None
depends_on = None

from alembic import op


def upgrade():
    op.execute(
        "ALTER TABLE resumes "
        "ADD COLUMN IF NOT EXISTS processing_failed BOOLEAN NOT NULL DEFAULT FALSE"
    )
    op.execute(
        "ALTER TABLE resumes "
        "ADD COLUMN IF NOT EXISTS failure_detail VARCHAR(2048)"
    )


def downgrade():
    op.execute("ALTER TABLE resumes DROP COLUMN IF EXISTS failure_detail")
    op.execute("ALTER TABLE resumes DROP COLUMN IF EXISTS processing_failed")
