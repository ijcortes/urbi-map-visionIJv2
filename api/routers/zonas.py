"""Compra de zonas patrocinadas por el realtor (self-serve).

Flujo: /disponibles (ver libres) → /checkout (crear pago) → pasarela → webhook
APROBADO → procesar_pago_zona (auto-asigna). Sin pasarela conectada, /checkout
devuelve modo 'simulado' y /confirmar-simulado completa el pago en dev.

⚠️ La zona SOLO se asigna tras pago verificado (webhook o confirmador dev), nunca
desde el redirect de éxito del front.
"""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.db import get_pool
from api.dependencies import get_current_user
from api.services.zona_sponsor_service import (
    ZonaOcupadaError, get_or_create_agency, precio_para_nivel, precio_zona, procesar_pago_zona,
    zona_ocupada_por_otro,
)

router = APIRouter()


def _gateway_configurado() -> bool:
    return bool(os.getenv("STRIPE_SECRET_KEY"))


def _simulacion_habilitada() -> bool:
    # /confirmar-simulado asigna una zona de PAGO sin cobrar → atajo solo-dev.
    # Debe habilitarse explícitamente; NUNCA inferir "dev" de la ausencia de
    # STRIPE_SECRET_KEY (si esa var falta en prod, el atajo quedaría abierto).
    return os.getenv("ENABLE_SIMULATED_PAYMENTS", "").lower() in ("1", "true", "yes")


async def _agente_activo(user: dict, pool) -> str:
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT id, estado::text AS estado FROM agent WHERE usuario_id = $1", user.get("id"))
    if not row:
        raise HTTPException(status_code=403, detail="No eres agente")
    if row["estado"] != "activo":
        raise HTTPException(status_code=403, detail="Tu cuenta de agente no está activa")
    return str(row["id"])


@router.get("/disponibles")
async def zonas_disponibles(user: dict = Depends(get_current_user), pool=Depends(get_pool)):
    """Catálogo de zonas (Medellín) + cuáles están ocupadas (patrocinador activo)."""
    async with pool.acquire() as conn:
        comunas = await conn.fetch(
            "SELECT DISTINCT bc.cd_comuna, INITCAP(LOWER(b.comuna)) AS nombre, znp.nivel "
            "FROM analytics.barrios_cd bc JOIN raw.barrios b ON b.id = bc.barrio_id "
            "LEFT JOIN analytics.zonas_nivel_precio znp "
            "  ON znp.zona_nivel = 'comuna' AND znp.zona_codigo = bc.cd_comuna::text "
            "WHERE b.municipio ILIKE '%medellin%' AND bc.cd_comuna IS NOT NULL ORDER BY bc.cd_comuna"
        )
        barrios = await conn.fetch(
            "SELECT b.id, INITCAP(LOWER(b.nombre)) AS nombre, bc.cd_comuna, znp.nivel "
            "FROM raw.barrios b JOIN analytics.barrios_cd bc ON bc.barrio_id = b.id "
            "LEFT JOIN analytics.zonas_nivel_precio znp "
            "  ON znp.zona_nivel = 'barrio' AND znp.zona_codigo = b.id::text "
            "WHERE b.municipio ILIKE '%medellin%' AND bc.cd_comuna IS NOT NULL ORDER BY b.nombre"
        )
        ocup = await conn.fetch(
            "SELECT zona_nivel::text AS nivel, zona_codigo FROM sponsorship "
            "WHERE estado = 'activa' AND CURRENT_DATE BETWEEN fecha_inicio AND fecha_fin"
        )
    return {
        "comunas": [
            {"cd_comuna": r["cd_comuna"], "nombre": r["nombre"], "nivel": r["nivel"] or "C",
             "precio_mensual": precio_para_nivel("comuna", r["nivel"])}
            for r in comunas
        ],
        "barrios": [
            {"id": r["id"], "nombre": r["nombre"], "cd_comuna": r["cd_comuna"], "nivel": r["nivel"] or "C",
             "precio_mensual": precio_para_nivel("barrio", r["nivel"])}
            for r in barrios
        ],
        "ocupadas": {
            "comuna": [r["zona_codigo"] for r in ocup if r["nivel"] == "comuna"],
            "barrio": [r["zona_codigo"] for r in ocup if r["nivel"] == "barrio"],
        },
        "precios_por_nivel": {
            nivel: {"comuna": precio_para_nivel("comuna", nivel), "barrio": precio_para_nivel("barrio", nivel)}
            for nivel in ("A", "B", "C", "D")
        },
    }


class ZonaCheckout(BaseModel):
    zona_nivel: str
    zona_codigo: str
    meses: int = Field(default=1, ge=1, le=12)


@router.post("/checkout")
async def checkout(body: ZonaCheckout, user: dict = Depends(get_current_user), pool=Depends(get_pool)):
    """Inicia la compra de una zona. Devuelve checkout_url (pasarela) o modo simulado."""
    if body.zona_nivel not in ("comuna", "barrio"):
        raise HTTPException(status_code=400, detail="zona_nivel debe ser comuna o barrio")
    agent_id = await _agente_activo(user, pool)
    async with pool.acquire() as conn:
        agency_id = await get_or_create_agency(conn, agent_id)
        if await zona_ocupada_por_otro(conn, body.zona_nivel, body.zona_codigo, agency_id):
            raise HTTPException(status_code=409, detail="Esa zona ya tiene patrocinador")
        precio = await precio_zona(conn, body.zona_nivel, body.zona_codigo)

    if _gateway_configurado():
        # Una sola ruta de pago: Realtor Preferido (GHL/Stripe + ledger por pago_ref).
        raise HTTPException(status_code=410, detail="Usa POST /realtor-preferido/checkout")
    return {
        "modo": "simulado",
        "zona_nivel": body.zona_nivel, "zona_codigo": body.zona_codigo, "meses": body.meses,
        "precio_mensual": precio, "total": precio * body.meses,
        "mensaje": "Pasarela no conectada. Confirma con /zonas/confirmar-simulado (solo dev).",
    }


@router.post("/confirmar-simulado")
async def confirmar_simulado(body: ZonaCheckout, user: dict = Depends(get_current_user), pool=Depends(get_pool)):
    """DEV: simula el webhook de pago aprobado → asigna la zona. Deshabilitado
    cuando hay pasarela real configurada (ahí manda el webhook)."""
    if _gateway_configurado() or not _simulacion_habilitada():
        raise HTTPException(status_code=403, detail="Confirmación simulada deshabilitada")
    agent_id = await _agente_activo(user, pool)
    try:
        sid = await procesar_pago_zona(pool, agent_id, body.zona_nivel, body.zona_codigo, body.meses)
    except ZonaOcupadaError:
        raise HTTPException(status_code=409, detail="Esa zona ya tiene patrocinador")
    return {"ok": True, "sponsorship_id": sid, "estado": "activa"}
