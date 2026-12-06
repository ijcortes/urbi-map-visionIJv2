"""G12: operación del admin — bandeja única, tablero de negocio, salud del pipeline, rechazo de eventos/tiendas."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from api.db import get_pool
from api.limiter import limiter
from api.routers.admin import _audit, require_admin

router = APIRouter()

# Cada entrada = una cola que hoy vive en su propio endpoint: (clave, etiqueta, pestaña/ruta del panel, SQL de conteo).
_COLAS = [
    ("agentes_pendientes", "Agentes por aprobar", "realtors", "SELECT count(*) FROM agent WHERE estado = 'pendiente'"),
    ("listings_en_revision", "Listings de propietarios por moderar", "listings", "SELECT count(*) FROM listing WHERE estado = 'en_revision'"),
    ("reclamos", "Reclamos de inmueble", "listings", "SELECT count(*) FROM listing_reclamo WHERE estado = 'pendiente'"),
    ("aplicaciones", "Aplicaciones (embajador/afiliado/pasante)", "comunidad",
     "SELECT (SELECT count(*) FROM aplicacion_referidor WHERE estado = 'nuevo') + "
     "(SELECT count(*) FROM aplicaciones_pasantia WHERE COALESCE(estado,'nuevo') = 'nuevo')"),
    ("posts", "Posts de comunidad por moderar", "comunidad", "SELECT count(*) FROM comunidad_post WHERE estado = 'pendiente'"),
    ("eventos", "Eventos por aprobar", "eventos",
     "SELECT count(*) FROM eventos WHERE activo = false AND subido_por IS NOT NULL AND rechazado_at IS NULL"),
    ("tiendas", "Negocios por aprobar", "negocios",
     "SELECT count(*) FROM tiendas WHERE activo = false AND subido_por IS NOT NULL AND rechazado_at IS NULL"),
    ("pagos_huerfanos", "Pagos cobrados sin slot", "realtors", "SELECT count(*) FROM realtor_pago_huerfano WHERE estado = 'pendiente'"),
    ("fallos_ghl", "Fallos de sincronización con GHL", "seguridad", "SELECT count(*) FROM ghl_push_failures WHERE resolved_at IS NULL"),
    ("leads_sin_agente", "Leads de propietario en pool / sin agente", "leads",
     "SELECT count(*) FROM intake WHERE estado IN ('nuevo','en_pool')"),
]


@router.get("/bandeja")
@limiter.limit("60/minute")
async def bandeja(request: Request, admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    """Una sola pantalla de 'qué requiere mi acción': conteo por cola. Una cola rota no tumba las demás."""
    items = []
    for clave, etiqueta, tab, sql in _COLAS:
        try:
            n = int(await pool.fetchval(sql) or 0)
            err = None
        except Exception as e:  # tabla ausente en un entorno nuevo
            n, err = 0, type(e).__name__
        items.append({"clave": clave, "etiqueta": etiqueta, "tab": tab, "pendientes": n, "error": err})
    return {"total": sum(i["pendientes"] for i in items), "colas": items}


@router.get("/negocio")
@limiter.limit("60/minute")
async def negocio(request: Request, admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    """MRR, ocupación y vencimientos a partir de sponsorship (zonas) y realtor_slot."""
    z = await pool.fetchrow(
        """SELECT count(*) FILTER (WHERE estado='activa' AND fecha_fin >= CURRENT_DATE) AS activas,
                  COALESCE(sum(precio_mensual) FILTER (WHERE estado='activa' AND fecha_fin >= CURRENT_DATE),0) AS mrr,
                  count(*) FILTER (WHERE estado='activa' AND fecha_fin BETWEEN CURRENT_DATE AND CURRENT_DATE + 7) AS vence_7d,
                  count(*) FILTER (WHERE estado='activa' AND fecha_fin BETWEEN CURRENT_DATE AND CURRENT_DATE + 30) AS vence_30d,
                  count(*) FILTER (WHERE estado='cancelada' AND cancelled_at >= date_trunc('month', now())) AS canceladas_mes,
                  count(*) FILTER (WHERE estado='activa' AND fecha_fin < CURRENT_DATE) AS vencidas_sin_marcar
           FROM sponsorship""")
    por_nivel = await pool.fetch(
        """SELECT zona_nivel::text AS nivel, count(*) AS activas, COALESCE(sum(precio_mensual),0) AS mrr
           FROM sponsorship WHERE estado='activa' AND fecha_fin >= CURRENT_DATE GROUP BY 1 ORDER BY 1""")
    vencen = await pool.fetch(
        """SELECT s.id::text, s.zona_nivel::text AS zona_nivel, s.zona_codigo, s.precio_mensual, s.fecha_fin,
                  (s.fecha_fin - CURRENT_DATE) AS dias
           FROM sponsorship s WHERE s.estado='activa' AND s.fecha_fin BETWEEN CURRENT_DATE AND CURRENT_DATE + 30
           ORDER BY s.fecha_fin LIMIT 50""")
    sl = await pool.fetchrow(
        """SELECT count(*) FILTER (WHERE estado='activa') AS activos,
                  (SELECT count(*) FROM realtor_slot_config) AS posiciones
           FROM realtor_slot""")
    return {
        "zonas": {"activas": z["activas"], "mrr": float(z["mrr"]), "vence_7d": z["vence_7d"], "vence_30d": z["vence_30d"],
                  "canceladas_mes": z["canceladas_mes"], "vencidas_sin_marcar": z["vencidas_sin_marcar"]},
        "por_nivel": [{"nivel": r["nivel"], "activas": r["activas"], "mrr": float(r["mrr"])} for r in por_nivel],
        "vencen_30d": [{"id": r["id"], "zona_nivel": r["zona_nivel"], "zona_codigo": r["zona_codigo"],
                        "precio_mensual": float(r["precio_mensual"]), "fecha_fin": r["fecha_fin"].isoformat(),
                        "dias": r["dias"]} for r in vencen],
        "slots": {"activos": sl["activos"], "posiciones_por_comunidad": sl["posiciones"]},
    }


@router.get("/pipeline")
@limiter.limit("30/minute")
async def pipeline(request: Request, admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    """Último run por job de cron; marca los que fallaron o quedaron colgados (finished_at NULL > 3 h)."""
    try:
        rows = await pool.fetch(
            """SELECT DISTINCT ON (job) job, started_at, finished_at, ok, exit_code,
                      (finished_at IS NULL AND started_at < now() - interval '3 hours') AS colgado
               FROM raw.cron_runs ORDER BY job, started_at DESC""")
    except Exception:
        return {"jobs": [], "problemas": 0, "nota": "raw.cron_runs no existe en este entorno"}
    jobs = [{"job": r["job"], "ultimo_inicio": r["started_at"].isoformat(),
             "ok": r["ok"], "exit_code": r["exit_code"], "colgado": r["colgado"]} for r in rows]
    return {"jobs": jobs, "problemas": sum(1 for j in jobs if j["colgado"] or j["ok"] is False)}


class RechazoIn(BaseModel):
    motivo: str = Field(min_length=3, max_length=500)


async def _rechazar(request, admin, pool, tabla: str, etiqueta: str, item_id: int, motivo: str) -> dict:
    row = await pool.fetchrow(
        f"UPDATE {tabla} SET rechazado_at = NOW(), motivo_rechazo = $2, updated_at = NOW() "
        f"WHERE id = $1 AND activo = false AND rechazado_at IS NULL AND subido_por IS NOT NULL "
        f"RETURNING id, (SELECT email FROM usuarios WHERE id = subido_por) AS email",
        item_id, motivo)
    if not row:
        raise HTTPException(status_code=404, detail=f"{etiqueta} no encontrado o ya resuelto")
    await _audit(pool, admin, f"rechazar_{tabla[:-1]}", tabla[:-1], str(item_id), {"motivo": motivo}, request)
    if row["email"]:
        from api.utils import ghl_client
        from api.utils.email import send_email
        ghl_client.spawn(send_email(
            row["email"], f"Tu {etiqueta.lower()} no fue aprobado",
            f"<p>Revisamos tu {etiqueta.lower()} y no pudimos publicarlo por ahora.</p>"
            f"<p><b>Motivo:</b> {motivo.replace('<', '&lt;')}</p><p>Puedes corregirlo y enviarlo de nuevo.</p>"))
    return {"id": item_id, "rechazado": True}


@router.post("/eventos/{evento_id}/rechazar")
@limiter.limit("30/minute")
async def rechazar_evento(request: Request, evento_id: int, body: RechazoIn, admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    return await _rechazar(request, admin, pool, "eventos", "Evento", evento_id, body.motivo.strip())


@router.post("/tiendas/{tienda_id}/rechazar")
@limiter.limit("30/minute")
async def rechazar_tienda(request: Request, tienda_id: int, body: RechazoIn, admin: dict = Depends(require_admin), pool=Depends(get_pool)):
    return await _rechazar(request, admin, pool, "tiendas", "Negocio", tienda_id, body.motivo.strip())
