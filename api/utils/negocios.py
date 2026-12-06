"""Helpers compartidos del negocio local (G8)."""
from typing import Optional

from fastapi import HTTPException

# Mismas 29 categorías del CHECK `tiendas_categoria_check`.
CATEGORIAS_TIENDA = frozenset({
    "brunch", "almuerzo", "cena", "bares", "cafes", "comida_rapida", "panaderia", "asiatica",
    "medicos", "dentistas", "dermatologia", "fisioterapia", "masajes_spa", "peluquerias",
    "estetica", "gimnasios", "yoga", "remodelaciones", "plomeria", "electricistas", "mudanzas",
    "cerrajeria", "jardineria", "bancos", "mascotas", "parqueaderos", "segunda_mano",
    "agente_inmobiliario", "otro",
})
PLANES_NEGOCIO = ("free", "hotspot", "featured")
MAX_PENDIENTES_POR_USUARIO = 5


async def validar_barrio(pool, barrio_id: Optional[int]) -> None:
    """422 (no 500 por FK) si el barrio no existe."""
    if barrio_id is None:
        return
    ok = await pool.fetchval("SELECT 1 FROM raw.barrios WHERE id = $1", barrio_id)
    if not ok:
        raise HTTPException(status_code=422, detail="El barrio indicado no existe")


async def geocodificar_tienda(pool, tienda_id: int) -> bool:
    """Si la tienda no tiene lat/lon, usa un punto dentro de su barrio (nunca pisa coordenadas reales)."""
    row = await pool.fetchrow(
        """
        UPDATE public.tiendas t
        SET lat = ST_Y(ST_PointOnSurface(b.geometry)), lon = ST_X(ST_PointOnSurface(b.geometry)),
            updated_at = NOW()
        FROM raw.barrios b
        WHERE t.id = $1 AND t.barrio_id = b.id AND t.lat IS NULL AND t.lon IS NULL
          AND b.geometry IS NOT NULL
        RETURNING t.id
        """,
        tienda_id,
    )
    return row is not None
