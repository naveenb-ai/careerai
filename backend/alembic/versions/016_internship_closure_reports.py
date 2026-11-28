"""add internship_closure_reports table

Each row represents one user's report that a listing's external
application page is closed. The endpoint checks the count against
REPORT_CLOSURE_QUORUM before deactivating the listing, so no single
user can remove a listing for all users.

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-11-28
"""

revision = "c9d0e1f2a3b4"
down_revision = "b8c9d0e1f2a3"
branch_labels = None
depends_on = None

from alembic import op


def upgrade():
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS internship_closure_reports (
            id            SERIAL PRIMARY KEY,
            internship_id INTEGER NOT NULL REFERENCES internships(id) ON DELETE CASCADE,
            user_id       INTEGER NOT NULL REFERENCES users(id)       ON DELETE CASCADE,
            reported_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            CONSTRAINT uq_closure_report_user_internship
                UNIQUE (internship_id, user_id)
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_closure_report_internship "
        "ON internship_closure_reports (internship_id)"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS idx_closure_report_internship")
    op.execute("DROP TABLE IF EXISTS internship_closure_reports")
