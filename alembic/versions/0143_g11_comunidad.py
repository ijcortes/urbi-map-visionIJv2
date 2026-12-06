"""g11: aplicaciones revisables (código, motivo, revisor) y posts con motivo de rechazo

- aplicacion_referidor: codigo (único), motivo, revisado_at/por; estado NULL → 'nuevo'.
- aplicaciones_pasantia: motivo, revisado_at/por.
- comunidad_post: motivo_rechazo, revisado_at (se avisa al autor).

Revision ID: 0143
Revises: 0142
"""
from alembic import op

revision = "0143"
down_revision = "0142"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE public.aplicacion_referidor SET estado = 'nuevo' WHERE estado IS NULL")
    op.execute("ALTER TABLE public.aplicacion_referidor ALTER COLUMN estado SET DEFAULT 'nuevo'")
    for col in ("codigo varchar", "motivo text", "revisado_at timestamp", "revisado_por text"):
        op.execute(f"ALTER TABLE public.aplicacion_referidor ADD COLUMN IF NOT EXISTS {col}")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_aplicacion_referidor_codigo "
               "ON public.aplicacion_referidor (codigo) WHERE codigo IS NOT NULL")
    for col in ("motivo text", "revisado_at timestamp", "revisado_por text"):
        op.execute(f"ALTER TABLE public.aplicaciones_pasantia ADD COLUMN IF NOT EXISTS {col}")
    op.execute("ALTER TABLE public.comunidad_post ADD COLUMN IF NOT EXISTS motivo_rechazo text")
    op.execute("ALTER TABLE public.comunidad_post ADD COLUMN IF NOT EXISTS revisado_at timestamp")
    op.execute("CREATE INDEX IF NOT EXISTS ix_comunidad_post_email ON public.comunidad_post (lower(autor_email), estado)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_comunidad_post_email")
    op.execute("ALTER TABLE public.comunidad_post DROP COLUMN IF EXISTS revisado_at")
    op.execute("ALTER TABLE public.comunidad_post DROP COLUMN IF EXISTS motivo_rechazo")
    for col in ("revisado_por", "revisado_at", "motivo"):
        op.execute(f"ALTER TABLE public.aplicaciones_pasantia DROP COLUMN IF EXISTS {col}")
    op.execute("DROP INDEX IF EXISTS ux_aplicacion_referidor_codigo")
    for col in ("revisado_por", "revisado_at", "motivo", "codigo"):
        op.execute(f"ALTER TABLE public.aplicacion_referidor DROP COLUMN IF EXISTS {col}")
