"""intake.recordatorio_at: marca el aviso de las 12 h al realtor que aún no acepta el lead (G2)

Revision ID: 0138
Revises: 0137
"""
from alembic import op

revision = "0138"
down_revision = "0137"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE intake ADD COLUMN IF NOT EXISTS recordatorio_at timestamptz")


def downgrade() -> None:
    op.execute("ALTER TABLE intake DROP COLUMN IF EXISTS recordatorio_at")
