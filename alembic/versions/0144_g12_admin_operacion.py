"""g12: operación del admin — rechazo de eventos/tiendas, cancelación lógica de zonas, audit log inmutable

- eventos/tiendas: motivo_rechazo, rechazado_at (hoy solo se podía aprobar; lo demás quedaba pendiente para siempre).
- sponsorship: cancelled_at/cancelled_by (quitar_zona deja de ser DELETE duro: conserva churn y MRR).
- admin_audit_log: trigger que bloquea UPDATE/DELETE (el log es append-only de verdad).

Revision ID: 0144
Revises: 0143
"""
from alembic import op

revision = "0144"
down_revision = "0143"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for t in ("eventos", "tiendas"):
        op.execute(f"ALTER TABLE public.{t} ADD COLUMN IF NOT EXISTS motivo_rechazo text")
        op.execute(f"ALTER TABLE public.{t} ADD COLUMN IF NOT EXISTS rechazado_at timestamptz")
    op.execute("ALTER TABLE public.sponsorship ADD COLUMN IF NOT EXISTS cancelled_at timestamptz")
    op.execute("ALTER TABLE public.sponsorship ADD COLUMN IF NOT EXISTS cancelled_by text")
    op.execute("""
        CREATE OR REPLACE FUNCTION public.admin_audit_log_inmutable() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'admin_audit_log es append-only (% bloqueado)', TG_OP;
        END; $$ LANGUAGE plpgsql
    """)
    op.execute("DROP TRIGGER IF EXISTS trg_admin_audit_log_inmutable ON public.admin_audit_log")
    op.execute("""
        CREATE TRIGGER trg_admin_audit_log_inmutable
        BEFORE UPDATE OR DELETE ON public.admin_audit_log
        FOR EACH ROW EXECUTE FUNCTION public.admin_audit_log_inmutable()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_admin_audit_log_inmutable ON public.admin_audit_log")
    op.execute("DROP FUNCTION IF EXISTS public.admin_audit_log_inmutable()")
    op.execute("ALTER TABLE public.sponsorship DROP COLUMN IF EXISTS cancelled_by, DROP COLUMN IF EXISTS cancelled_at")
    for t in ("eventos", "tiendas"):
        op.execute(f"ALTER TABLE public.{t} DROP COLUMN IF EXISTS rechazado_at, DROP COLUMN IF EXISTS motivo_rechazo")
