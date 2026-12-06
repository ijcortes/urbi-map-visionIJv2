"""g8: puente lead→tienda, lat/lon desde el barrio, índice de dueño

- leads_negocio.tienda_id / nota / updated_at (puente lead → tienda y rastro del admin)
- backfill lat/lon (centroide del barrio) en tiendas activas sin coordenadas, para que salgan en el mapa
- índice por dueño (mis-negocios, tope de pendientes)

Revision ID: 0141
Revises: 0140
"""
from alembic import op

revision = "0141"
down_revision = "0140"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.leads_negocio ADD COLUMN IF NOT EXISTS tienda_id integer REFERENCES public.tiendas(id) ON DELETE SET NULL")
    op.execute("ALTER TABLE public.leads_negocio ADD COLUMN IF NOT EXISTS nota text")
    op.execute("ALTER TABLE public.leads_negocio ADD COLUMN IF NOT EXISTS updated_at timestamp without time zone")
    op.execute("CREATE INDEX IF NOT EXISTS ix_tiendas_subido_por ON public.tiendas (subido_por) WHERE subido_por IS NOT NULL")
    op.execute(
        """
        UPDATE public.tiendas t
        SET lat = ST_Y(ST_PointOnSurface(b.geometry)), lon = ST_X(ST_PointOnSurface(b.geometry))
        FROM raw.barrios b
        WHERE t.barrio_id = b.id AND t.lat IS NULL AND t.lon IS NULL AND b.geometry IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS public.ix_tiendas_subido_por")
    op.execute("ALTER TABLE public.leads_negocio DROP COLUMN IF EXISTS updated_at")
    op.execute("ALTER TABLE public.leads_negocio DROP COLUMN IF EXISTS nota")
    op.execute("ALTER TABLE public.leads_negocio DROP COLUMN IF EXISTS tienda_id")
