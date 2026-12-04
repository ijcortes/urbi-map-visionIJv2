"""realtor_pago_huerfano: cola de pagos cobrados que no pudieron activar slot

Un pago aprobado (webhook GHL/Stripe) que falla por 'sin slots'/'agente no encontrado' deja
una fila aquí para que un humano reasigne o reembolse (antes solo logger.error).

Revision ID: 0137
Revises: 0136
"""
from alembic import op

revision = "0137"
down_revision = "0136"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE IF NOT EXISTS realtor_pago_huerfano (
        pago_ref    TEXT PRIMARY KEY,
        agent_id    TEXT,
        agent_email TEXT,
        zona_nivel  TEXT,
        zona_codigo TEXT,
        meses       INT,
        motivo      TEXT NOT NULL,
        estado      TEXT NOT NULL DEFAULT 'pendiente' CHECK (estado IN ('pendiente','resuelto')),
        nota        TEXT,
        created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
        resuelto_at TIMESTAMPTZ
    )""")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS realtor_pago_huerfano")
