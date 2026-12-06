"""Reclamos de inmuebles scrapeados (G9): validación de teléfono y ruteo único al realtor.

Un reclamo es una AFIRMACIÓN no verificada. Solo el primero de un inmueble genera
lead (intake) al realtor; los siguientes quedan pendientes para que el admin decida
quién es el dueño real (sin 3 intakes por el mismo inmueble).
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from types import SimpleNamespace
from typing import Any, Optional

from api.services.asignador_service import asignar_intake
from api.services.intake_service import get_or_create_owner

logger = logging.getLogger(__name__)

_INTAKE_TIPO = {
    "apartamento": "apartamento", "apartaestudio": "apartamento",
    "casa": "casa", "local": "local", "oficina": "oficina",
    "bodega": "local", "lote": "lote", "finca": "finca",
}


def normalizar_telefono(raw: Optional[str]) -> Optional[str]:
    """Devuelve el teléfono con solo dígitos (y '+' inicial) o None si es inválido.
    Acepta 7–15 dígitos; rechaza letras ('abc')."""
    s = (raw or "").strip()
    if not s or re.search(r"[A-Za-z]", s):
        return None
    if not re.fullmatch(r"\+?[\d\s().\-]+", s):
        return None
    digitos = re.sub(r"\D", "", s)
    if not (7 <= len(digitos) <= 15):
        return None
    return ("+" if s.startswith("+") else "") + digitos


async def hay_reclamo_competidor(pool: Any, listing_url: str, usuario_id: int) -> bool:
    """¿Otro usuario ya tiene un reclamo vivo (pendiente/aprobado) sobre este inmueble?"""
    return bool(await pool.fetchval(
        "SELECT 1 FROM listing_reclamo WHERE listing_url = $1 AND usuario_id <> $2 "
        "AND estado IN ('pendiente','aprobado') LIMIT 1",
        listing_url, usuario_id,
    ))


async def enrutar_reclamo(pool: Any, reclamo_id: str) -> Optional[str]:
    """Crea el intake (lead al realtor de zona) de un reclamo y lo asigna.
    Idempotente: si el reclamo ya tiene intake_id lo devuelve. Falla suave → None."""
    rec = await pool.fetchrow(
        "SELECT r.id::text AS id, r.usuario_id, r.listing_url, r.mensaje, r.matricula_declarada, "
        "r.intake_id::text AS intake_id, u.email, u.nombre, u.apellido "
        "FROM listing_reclamo r JOIN usuarios u ON u.id = r.usuario_id WHERE r.id = $1::uuid",
        reclamo_id,
    )
    if not rec:
        return None
    if rec["intake_id"]:
        return rec["intake_id"]
    row = await pool.fetchrow(
        """SELECT lat, lon, tipo_operacion, tipo_inmueble, barrio_id, precio_cop,
                  area_m2, habitaciones, banos
           FROM staging.stg_listings_unificado WHERE url = $1 LIMIT 1""",
        rec["listing_url"],
    )
    if not row or row["lat"] is None or row["lon"] is None:
        return None
    try:
        owner_id = await get_or_create_owner(
            {"id": rec["usuario_id"], "email": rec["email"],
             "nombre": rec["nombre"], "apellido": rec["apellido"]}, pool)
        operacion = "arriendo" if (row["tipo_operacion"] or "") == "arriendo" else "venta"
        tipo_intake = _INTAKE_TIPO.get((row["tipo_inmueble"] or "").lower(), "apartamento")
        barrio_id = row["barrio_id"]
        zona_codigo = str(barrio_id) if barrio_id is not None else None
        barrio_nom = municipio_nom = None
        if barrio_id is not None:
            brow = await pool.fetchrow(
                "SELECT nombre, municipio FROM raw.barrios WHERE id = $1", barrio_id)
            if brow:
                barrio_nom, municipio_nom = brow["nombre"], brow["municipio"]
        hab = int(row["habitaciones"]) if row["habitaciones"] is not None else None
        ban = int(row["banos"]) if row["banos"] is not None else None
        declaraciones = {"origen": "reclamo", "listing_url": rec["listing_url"],
                         "matricula_declarada": rec["matricula_declarada"]}
        intake_id = str(uuid.uuid4())
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO intake (
                    id, owner_id, listing_id, estado, operacion, tipo_inmueble,
                    geom, municipio, barrio, zona_nivel, zona_codigo,
                    direccion_aprox, precio_esperado, area_m2, habitaciones,
                    banos, declaraciones
                ) VALUES (
                    $1, $2, NULL, 'nuevo', $3, $4,
                    ST_SetSRID(ST_MakePoint($5, $6), 4326), $7, $8, 'barrio', $9,
                    $10, $11, $12, $13, $14, $15::jsonb
                )
                """,
                intake_id, owner_id, operacion, tipo_intake,
                row["lon"], row["lat"], municipio_nom, barrio_nom, zona_codigo,
                rec["mensaje"], row["precio_cop"], row["area_m2"], hab, ban,
                json.dumps(declaraciones),
            )
            await conn.execute(
                "UPDATE listing_reclamo SET intake_id = $1::uuid WHERE id = $2::uuid",
                intake_id, reclamo_id)
        await asignar_intake(
            SimpleNamespace(id=intake_id, estado="nuevo", agent_id=None,
                            zona_codigo=zona_codigo, geom=f"POINT({row['lon']} {row['lat']})"),
            pool,
        )
        return intake_id
    except Exception:
        logger.exception("enrutar_reclamo: falló para reclamo %s", reclamo_id)
        return None
