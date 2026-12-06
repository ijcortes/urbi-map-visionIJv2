"""Verificación manual de agentes (admin) — cola + aprobar/rechazar/suspender."""
import os
from types import SimpleNamespace

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from api.db import get_pool
from api.utils import ghl_client
from api.limiter import limiter
from api.routers.admin import _audit, _verify_admin_password, require_admin
from api.services.agent_service import (
    AgentError, aprobar_agente, reactivar_agente, rechazar_agente, suspender_agente,
)

router = APIRouter()


class MotivoRequest(BaseModel):
    motivo: str


class AprobarRequest(BaseModel):
    password: str  # re-auth: aprobar un agente le da acceso pagado a zonas


class MotivoConPasswordRequest(BaseModel):
    motivo: str
    password: str  # re-auth: suspender revoca acceso ya pagado


async def _cargar_agent(agent_id: str, pool):
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, estado, usuario_id, email, nombre FROM agent WHERE id = $1", agent_id
        )
    if not row:
        raise HTTPException(status_code=404, detail="Agente no encontrado")
    return SimpleNamespace(**dict(row))


@router.get("/agentes")
async def cola_agentes(estado: str = Query("pendiente"), admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    """Cola de verificación. Por defecto los 'pendiente'."""
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, email, nombre, telefono, estado, usuario_id, created_at "
            "FROM agent WHERE estado = $1 ORDER BY created_at ASC",
            estado,
        )
    return [dict(r) for r in rows]


@router.post("/agentes/{agent_id}/aprobar")
@limiter.limit("30/minute")
async def aprobar(request: Request, agent_id: str, req: AprobarRequest = Body(...), admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    await _verify_admin_password(pool, admin, req.password)
    agent = await _cargar_agent(agent_id, pool)
    try:
        await aprobar_agente(agent, admin["email"], pool)
    except AgentError as e:
        raise HTTPException(status_code=409, detail=str(e))
    await _audit(pool, admin, "aprobar_agente", "agent", agent_id, None, request)
    if agent.email:
        from api.utils.email import notify_agente_aprobado
        app_url = os.getenv("APP_URL", "https://medellin.social")
        ghl_client.spawn(notify_agente_aprobado(agent.email, agent.nombre or "", f"{app_url}/realtor/dashboard"))
    ghl_client.spawn(ghl_client.sync_agent_safe(agent_id))
    return {"id": agent_id, "estado": "activo"}


@router.post("/agentes/{agent_id}/rechazar")
@limiter.limit("30/minute")
async def rechazar(request: Request, agent_id: str, req: MotivoRequest = Body(...), admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    agent = await _cargar_agent(agent_id, pool)
    try:
        await rechazar_agente(agent, admin["email"], req.motivo, pool)
    except AgentError as e:
        raise HTTPException(status_code=409, detail=str(e))
    await _audit(pool, admin, "rechazar_agente", "agent", agent_id, {"motivo": req.motivo}, request)
    if agent.email:
        from api.utils.email import notify_agente_rechazado
        app_url = os.getenv("APP_URL", "https://medellin.social")
        ghl_client.spawn(notify_agente_rechazado(agent.email, agent.nombre or "", req.motivo, f"{app_url}/agentes/registro"))
    ghl_client.spawn(ghl_client.sync_agent_safe(agent_id))
    return {"id": agent_id, "estado": "rechazado"}


@router.post("/agentes/{agent_id}/suspender")
@limiter.limit("30/minute")
async def suspender(request: Request, agent_id: str, req: MotivoConPasswordRequest = Body(...), admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    await _verify_admin_password(pool, admin, req.password)
    agent = await _cargar_agent(agent_id, pool)
    try:
        await suspender_agente(agent, admin["email"], req.motivo, pool)
    except AgentError as e:
        raise HTTPException(status_code=409, detail=str(e))
    await _audit(pool, admin, "suspender_agente", "agent", agent_id, {"motivo": req.motivo}, request)
    ghl_client.spawn(ghl_client.sync_agent_safe(agent_id))
    return {"id": agent_id, "estado": "inactivo"}


@router.post("/agentes/{agent_id}/reactivar")
@limiter.limit("30/minute")
async def reactivar(request: Request, agent_id: str, req: AprobarRequest = Body(...), admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    """inactivo → activo; rechazado → pendiente (reconsiderar). Antes no había camino de vuelta."""
    await _verify_admin_password(pool, admin, req.password)
    agent = await _cargar_agent(agent_id, pool)
    previo = str(getattr(agent.estado, "value", agent.estado))
    try:
        nuevo = await reactivar_agente(agent, admin["email"], pool)
    except AgentError as e:
        raise HTTPException(status_code=409, detail=str(e))
    await _audit(pool, admin, "reactivar_agente", "agent", agent_id, {"de": previo, "a": nuevo}, request)
    ghl_client.spawn(ghl_client.sync_agent_safe(agent_id))
    return {"id": agent_id, "estado": nuevo}


# ── Zonas del realtor (asignar/quitar patrocinio comuna/barrio) ───────────────
from api.services.zona_sponsor_service import (
    ZonaOcupadaError, asignar_zona as svc_asignar_zona,
)


@router.get("/agentes/{agent_id}/zonas")
async def zonas_agente(agent_id: str, admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    """Zonas (sponsorships) de la agencia del agente, con nombre resuelto."""
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT s.id, s.zona_nivel::text AS zona_nivel, s.zona_codigo, s.tier,
                   s.precio_mensual, s.fecha_inicio, s.fecha_fin, s.estado::text AS estado,
                   CASE
                     WHEN s.zona_nivel = 'comuna' THEN
                       (SELECT INITCAP(LOWER(b.comuna)) FROM raw.barrios b
                        JOIN analytics.barrios_cd bc ON bc.barrio_id = b.id
                        WHERE bc.cd_comuna::text = s.zona_codigo LIMIT 1)
                     WHEN s.zona_nivel = 'barrio' THEN
                       (SELECT INITCAP(LOWER(nombre)) FROM raw.barrios WHERE id::text = s.zona_codigo)
                     ELSE s.zona_codigo
                   END AS nombre
            FROM sponsorship s
            JOIN agency_member am ON am.agency_id = s.agency_id
            WHERE am.agent_id = $1
            ORDER BY s.estado, s.fecha_fin DESC
            """,
            agent_id,
        )
    return [
        {**dict(r), "precio_mensual": float(r["precio_mensual"] or 0),
         "fecha_inicio": r["fecha_inicio"].isoformat(), "fecha_fin": r["fecha_fin"].isoformat()}
        for r in rows
    ]


class ZonaCreate(BaseModel):
    zona_nivel: str            # comuna | barrio
    zona_codigo: str           # cd_comuna (comuna) | barrio_id (barrio)
    meses: int = Field(default=12, ge=1, le=60)
    precio_mensual: float | None = Field(default=None, gt=0)


async def _validar_zona_existe(conn, zona_nivel: str, zona_codigo: str) -> None:
    """422 si la zona no existe (evita asignar/cobrar códigos inventados)."""
    from api.services.realtor_preferido_service import SlotError, validar_zona
    try:
        await validar_zona(conn, zona_nivel, zona_codigo)
    except SlotError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/agentes/{agent_id}/zonas", status_code=201)
@limiter.limit("30/minute")
async def asignar_zona_admin(request: Request, agent_id: str, body: ZonaCreate = Body(...), admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    """Asignación manual (admin). Usa el mismo servicio que el webhook de pago."""
    await _cargar_agent(agent_id, pool)  # 404 si no existe
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await _validar_zona_existe(conn, body.zona_nivel, body.zona_codigo)
                sid = await svc_asignar_zona(conn, agent_id, body.zona_nivel, body.zona_codigo, body.meses, body.precio_mensual)
    except ValueError:
        raise HTTPException(status_code=400, detail="zona_nivel debe ser comuna o barrio")
    except ZonaOcupadaError:
        raise HTTPException(status_code=409, detail="Esa zona ya tiene patrocinador activo")
    await _audit(pool, admin, "asignar_zona", "sponsorship", str(sid),
                 {"agent_id": agent_id, "zona_nivel": body.zona_nivel, "zona_codigo": body.zona_codigo}, request)
    return {"id": sid, "estado": "activa"}


@router.delete("/sponsorship/{sponsorship_id}", status_code=204)
@limiter.limit("30/minute")
async def quitar_zona(request: Request, sponsorship_id: str, admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    # Cancelación lógica (B-06): conserva agente/zona/fechas/precio para churn y MRR.
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "UPDATE sponsorship SET estado = 'cancelada', cancelled_at = NOW(), cancelled_by = $2, updated_at = NOW() "
            "WHERE id = $1 AND estado <> 'cancelada' "
            "RETURNING agency_id, zona_nivel::text AS zona_nivel, zona_codigo, precio_mensual, fecha_inicio, fecha_fin",
            sponsorship_id, admin["email"])
    if not row:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    await _audit(pool, admin, "quitar_zona", "sponsorship", sponsorship_id, {
        "agency_id": str(row["agency_id"]), "zona_nivel": row["zona_nivel"], "zona_codigo": row["zona_codigo"],
        "precio_mensual": float(row["precio_mensual"]), "fecha_inicio": str(row["fecha_inicio"]),
        "fecha_fin": str(row["fecha_fin"])}, request)


@router.get("/zonas-catalogo")
async def zonas_catalogo(admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    """Comunas + barrios de Medellín para el selector de zonas."""
    async with pool.acquire() as conn:
        comunas = await conn.fetch(
            "SELECT DISTINCT bc.cd_comuna, INITCAP(LOWER(b.comuna)) AS nombre "
            "FROM analytics.barrios_cd bc JOIN raw.barrios b ON b.id = bc.barrio_id "
            "WHERE b.municipio ILIKE '%medellin%' AND bc.cd_comuna IS NOT NULL ORDER BY bc.cd_comuna"
        )
        barrios = await conn.fetch(
            "SELECT b.id, INITCAP(LOWER(b.nombre)) AS nombre, bc.cd_comuna "
            "FROM raw.barrios b JOIN analytics.barrios_cd bc ON bc.barrio_id = b.id "
            "WHERE b.municipio ILIKE '%medellin%' AND bc.cd_comuna IS NOT NULL ORDER BY b.nombre"
        )
    return {
        "comunas": [{"cd_comuna": r["cd_comuna"], "nombre": r["nombre"]} for r in comunas],
        "barrios": [{"id": r["id"], "nombre": r["nombre"], "cd_comuna": r["cd_comuna"]} for r in barrios],
    }


# ── Fallos de push a GHL (visibilidad + reintento manual) ────────────────────

class ReintentarFallosRequest(BaseModel):
    ids: list[int]


@router.get("/ghl/fallos")
async def ghl_fallos(
    abiertos: bool = Query(True),
    admin: dict = Depends(require_admin),
    pool=Depends(get_pool),
):
    """Pushes a GHL que fallaron. `agotado` = superó el tope de reintentos automáticos."""
    from api.services.ghl_retry_service import MAX_ATTEMPTS, listar_fallos
    fallos = await listar_fallos(pool, solo_abiertos=abiertos)
    return {"max_intentos": MAX_ATTEMPTS, "total": len(fallos), "fallos": fallos}


@router.post("/ghl/fallos/reintentar")
@limiter.limit("10/minute")
async def ghl_fallos_reintentar(
    request: Request,
    req: ReintentarFallosRequest = Body(...),
    admin: dict = Depends(require_admin),
    pool=Depends(get_pool),
):
    """Reintento manual (ignora backoff y tope). Máx. 50 ids por llamada."""
    from api.services.ghl_retry_service import reintentar_ids
    ids = req.ids[:50]
    res = await reintentar_ids(pool, ids)
    await _audit(pool, admin, "ghl_reintentar", "ghl_push_failures", None, {"ids": ids, **res}, request)
    return res
