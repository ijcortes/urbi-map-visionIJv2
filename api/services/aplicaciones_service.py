"""G11: revisión admin de aplicaciones (embajador/afiliado/pasantía) y posts de comunidad."""
import logging
import os
import secrets

from fastapi import HTTPException

from api.utils import email as email_mod
from api.utils.ghl_client import spawn

logger = logging.getLogger(__name__)
_APP_URL = lambda: os.getenv("APP_URL", "https://medellin.social")  # noqa: E731
_ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # sin 0/O/1/I/L
_PREFIJO = {"embajador": "EMB", "afiliado": "AFI"}


def _codigo(tipo: str) -> str:
    return f"{_PREFIJO[tipo]}-" + "".join(secrets.choice(_ALFABETO) for _ in range(6))


async def listar(pool, tipo: str | None, estado: str | None, limit: int = 100) -> list[dict]:
    """Cola unificada. Los estados 'nuevo'/NULL son pendientes."""
    rows = await pool.fetch(
        """
        SELECT * FROM (
          SELECT 'referidor'::text AS fuente, id, tipo, nombre, email, telefono, canal AS detalle,
                 barrio_id, COALESCE(estado,'nuevo') AS estado, codigo, motivo, created_at
          FROM public.aplicacion_referidor
          UNION ALL
          SELECT 'pasantia', id, 'pasante', nombre, email, telefono,
                 ruta_interes || ' · ' || programa_semestre, NULL, COALESCE(estado,'nuevo'), NULL, motivo, created_at
          FROM public.aplicaciones_pasantia
        ) a
        WHERE ($1::text IS NULL OR a.tipo = $1) AND ($2::text IS NULL OR a.estado = $2)
        ORDER BY created_at DESC LIMIT $3
        """,
        tipo, estado, limit,
    )
    return [dict(r, created_at=r["created_at"].isoformat() if r["created_at"] else None) for r in rows]


async def _crear_perfil(pool, tipo: str, app, codigo: str) -> None:
    """Si el aplicante ya tiene cuenta, deja listo su perfil público/atribución."""
    uid = await pool.fetchval("SELECT id FROM public.usuarios WHERE lower(email) = lower($1)", app["email"])
    if not uid:
        return
    if tipo == "embajador":
        await pool.execute(
            """INSERT INTO public.embajadores (usuario_id, barrio_id, codigo, activo, verificado)
               VALUES ($1, $2, $3, TRUE, TRUE) ON CONFLICT (codigo) DO NOTHING""",
            uid, app["barrio_id"], codigo)
    else:
        await pool.execute(
            """INSERT INTO public.afiliados (usuario_id, codigo_referido, activo)
               VALUES ($1, $2, TRUE) ON CONFLICT (codigo_referido) DO NOTHING""",
            uid, codigo)


async def aprobar_referidor(pool, app_id: int, admin_email: str) -> dict:
    app = await pool.fetchrow("SELECT * FROM public.aplicacion_referidor WHERE id=$1", app_id)
    if not app:
        raise HTTPException(404, "Aplicación no encontrada")
    if app["estado"] == "aprobado":  # idempotente: no regenera el código
        return {"id": app_id, "estado": "aprobado", "codigo": app["codigo"]}
    if app["estado"] == "rechazado":
        raise HTTPException(409, "La aplicación ya fue rechazada")
    for _ in range(5):
        codigo = _codigo(app["tipo"])
        row = await pool.fetchrow(
            """UPDATE public.aplicacion_referidor
               SET estado='aprobado', codigo=$2, revisado_at=NOW(), revisado_por=$3
               WHERE id=$1 AND COALESCE(estado,'nuevo') IN ('nuevo','revisando') AND NOT EXISTS
                 (SELECT 1 FROM public.aplicacion_referidor WHERE codigo=$2)
               RETURNING id""",
            app_id, codigo, admin_email)
        if row:
            break
    else:
        raise HTTPException(409, "No se pudo asignar el código; reintenta")
    await _crear_perfil(pool, app["tipo"], app, codigo)
    spawn(email_mod.notify_referidor_aprobado(app["email"], app["nombre"], app["tipo"], codigo, _APP_URL()))
    return {"id": app_id, "estado": "aprobado", "codigo": codigo}


async def rechazar_referidor(pool, app_id: int, motivo: str, admin_email: str) -> dict:
    app = await pool.fetchrow("SELECT * FROM public.aplicacion_referidor WHERE id=$1", app_id)
    if not app:
        raise HTTPException(404, "Aplicación no encontrada")
    if app["estado"] == "aprobado":
        raise HTTPException(409, "La aplicación ya fue aprobada")
    await pool.execute(
        "UPDATE public.aplicacion_referidor SET estado='rechazado', motivo=$2, revisado_at=NOW(), revisado_por=$3 WHERE id=$1",
        app_id, motivo, admin_email)
    spawn(email_mod.notify_aplicante_rechazada(app["email"], app["nombre"], app["tipo"], motivo))
    return {"id": app_id, "estado": "rechazado"}


async def resolver_pasantia(pool, app_id: int, estado: str, motivo: str | None, admin_email: str) -> dict:
    app = await pool.fetchrow("SELECT * FROM public.aplicaciones_pasantia WHERE id=$1", app_id)
    if not app:
        raise HTTPException(404, "Aplicación no encontrada")
    if app["estado"] in ("aprobado", "rechazado") and app["estado"] != estado:
        raise HTTPException(409, f"La aplicación ya está {app['estado']}")
    await pool.execute(
        "UPDATE public.aplicaciones_pasantia SET estado=$2, motivo=$3, revisado_at=NOW(), revisado_por=$4 WHERE id=$1",
        app_id, estado, motivo, admin_email)
    if app["estado"] != estado:
        if estado == "aprobado":
            spawn(email_mod.notify_pasante_aprobado(app["email"], app["nombre"], app["ruta_interes"]))
        elif estado == "rechazado":
            spawn(email_mod.notify_aplicante_rechazada(app["email"], app["nombre"], "pasantías", motivo or ""))
    return {"id": app_id, "estado": estado}
