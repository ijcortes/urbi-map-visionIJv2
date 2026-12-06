"""feat(g4): bitácora de consentimientos de habeas data por formulario

Los formularios de embajador, afiliado, pasantías, negocio, posts, visitas y
magic link no tienen fila en `usuarios`; esta tabla guarda la prueba de la
autorización (email, origen, versión del aviso, cuándo) — Decreto 1377 art. 5.

Revision ID: 0139
Revises: 0138
"""
from alembic import op

revision = "0139"
down_revision = "0138"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS public.consentimiento_datos (
            id BIGSERIAL PRIMARY KEY,
            email TEXT NOT NULL,
            origen TEXT NOT NULL,
            version TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )""")
    op.execute("CREATE INDEX IF NOT EXISTS ix_consentimiento_datos_email ON public.consentimiento_datos (lower(email))")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS public.consentimiento_datos")
