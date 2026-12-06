"""g9: reclamos resolubles (nota, resuelto_por, intake_id) e índice de matrícula

- listing_reclamo.nota / resuelto_por / intake_id: el admin resuelve el reclamo y se sabe
  si ya generó un lead (intake) para el realtor.
- índice por matrícula normalizada para el chequeo de duplicados al publicar.

Revision ID: 0142
Revises: 0141
"""
from alembic import op

revision = "0142"
down_revision = "0141"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.listing_reclamo ADD COLUMN IF NOT EXISTS nota text")
    op.execute("ALTER TABLE public.listing_reclamo ADD COLUMN IF NOT EXISTS resuelto_por text")
    op.execute("ALTER TABLE public.listing_reclamo ADD COLUMN IF NOT EXISTS intake_id uuid")
    op.execute("CREATE INDEX IF NOT EXISTS ix_listing_reclamo_url ON public.listing_reclamo (listing_url)")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_listing_matricula_norm ON public.listing "
        "(upper(regexp_replace(matricula_inmobiliaria, '[^A-Za-z0-9]', '', 'g'))) "
        "WHERE matricula_inmobiliaria IS NOT NULL"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS public.ix_listing_matricula_norm")
    op.execute("DROP INDEX IF EXISTS public.ix_listing_reclamo_url")
    op.execute("ALTER TABLE public.listing_reclamo DROP COLUMN IF EXISTS intake_id")
    op.execute("ALTER TABLE public.listing_reclamo DROP COLUMN IF EXISTS resuelto_por")
    op.execute("ALTER TABLE public.listing_reclamo DROP COLUMN IF EXISTS nota")
