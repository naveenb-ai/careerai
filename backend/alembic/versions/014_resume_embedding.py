"""add embedding column to resumes (Phase 4 dependency)

The engine has always joined `resumes r ON r.embedding IS NOT NULL` in raw SQL,
but the column was never declared in the model or any migration — a latent gap
that would break a freshly-provisioned DB. Phase 4 additionally needs the
embedding in Python (hybrid = 0.7*resume + 0.3*behavior), so this migration
documents and guarantees the column idempotently.

Additive, non-invasive. 384-dim matches all-MiniLM-L6-v2 output (EMBEDDING_DIM).

Revision ID: a7b8c9d0e1f2
Revises: f6a1b2c3d4e2
Create Date: 2026-08-10
"""

revision = 'a7b8c9d0e1f2'
down_revision = 'f6a1b2c3d4e2'
branch_labels = None
depends_on = None

from alembic import op


def upgrade():
    op.execute(
        "ALTER TABLE resumes "
        "ADD COLUMN IF NOT EXISTS embedding vector(384)"
    )


def downgrade():
    op.execute("ALTER TABLE resumes DROP COLUMN IF EXISTS embedding")
