"""fix(g3): agent.verificado — el perfil público (/listings/agentes/{id}) lo seleccionaba sin existir

Revision ID: 0140
Revises: 0139
"""
from alembic import op

revision = "0140"
down_revision = "0139"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.agent ADD COLUMN IF NOT EXISTS verificado boolean NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE public.agent DROP COLUMN IF EXISTS verificado")
