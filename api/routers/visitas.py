"""Solicitudes de visita a un listing — POST público desde el drawer del mapa."""
import asyncio
import json
import logging
import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from api.db import get_pool
from api.dependencies import get_optional_user
from api.limiter import limiter
from api.utils import ghl_client

router = APIRouter()
log = logging.getLogger(__name__)

# Buzón interno para visitas de inmuebles SIN agente patrocinador de la zona.
RENTAL_INQUIRIES_TO = os.getenv("RENTAL_INQUIRIES_TO", "rentalinquiries@medellinsocial.com")


def _send_visita_email(req: "VisitaRequest", fecha: Optional[datetime]) -> None:
    """Envía la solicitud al buzón interno vía SMTP. Si SMTP no está configurado,
    solo loguea (la fila ya quedó en DB, así que no se pierde nada). Nunca lanza."""
    host = os.getenv("SMTP_HOST")
    if not host:
        log.warning("SMTP no configurado; visita sin agente NO enviada por email: %s", req.listing_url)
        return
    remitente = os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or "noreply@medellinsocial.com"
    cuando = fecha.strftime("%Y-%m-%d %H:%M") if fecha else "sin fecha propuesta"
    msg = EmailMessage()
    msg["Subject"] = " ".join(f"Nueva solicitud de visita — {req.listing_url}".split())  # no CR/LF
    msg["From"] = remitente
    msg["To"] = RENTAL_INQUIRIES_TO
    msg.set_content(
        f"Nueva solicitud de visita (inmueble sin agente de zona).\n\n"
        f"Inmueble: {req.listing_url}\n"
        f"Nombre:   {req.nombre or '—'}\n"
        f"Teléfono: {req.telefono or '—'}\n"
        f"Fecha:    {cuando}\n"
        f"Mensaje:  {req.mensaje or '—'}\n"
    )
    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=10) as srv:
            srv.starttls()
            user, pw = os.getenv("SMTP_USER"), os.getenv("SMTP_PASS")
            if user and pw:
                srv.login(user, pw)
            srv.send_message(msg)
        log.info("Visita sin agente enviada a %s (%s)", RENTAL_INQUIRIES_TO, req.listing_url)
    except Exception:  # noqa: BLE001 — email es best-effort; la fila ya está en DB
        log.exception("Falló envío de email de visita para %s", req.listing_url)


async def notificar_visita_al_realtor(agent_id: str, visita_id: str, pool) -> None:
    """Email al realtor: te llegó un lead de COMPRADOR (visita). Espejo de
    `_notificar_lead_asignado` (que cubre los intakes/owner). Best-effort — jamás
    tumba la creación de la visita. Reusado por crear_visita y POST /ghl/leads."""
    try:
        from api.utils.email import esc, send_email  # import tardío: evita ciclo
        from api.utils.pii import mask_email

        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT a.email, a.nombre AS agente,
                       v.nombre AS comprador, v.telefono, v.fecha_visita,
                       v.intencion, v.presupuesto, v.listing_url
                FROM agent a, visita_solicitud v
                WHERE a.id = $1::uuid AND v.id = $2::uuid
                """,
                agent_id, visita_id,
            )
        if not row or not row["email"]:
            return
        app_url = os.getenv("APP_URL", "https://medellin.social")
        cuando = row["fecha_visita"].strftime("%Y-%m-%d %H:%M") if row["fecha_visita"] else "sin fecha propuesta"
        calif = " · ".join(filter(None, [row["intencion"], row["presupuesto"]]))
        await send_email(
            row["email"],
            f"Nuevo lead de visita — {row['comprador'] or 'un comprador'}",
            f"""
            <h3 style="color:#1D9E75">Te llegó un lead de comprador</h3>
            <p>Hola {esc(row['agente'])}, alguien quiere ver un inmueble de tu zona:</p>
            <p><strong>{esc(row['comprador'] or 'Un comprador')}</strong>{(' · ' + esc(row['telefono'])) if row['telefono'] else ''}</p>
            <p>Fecha propuesta: <strong>{esc(cuando)}</strong>{(' · ' + esc(calif)) if calif else ''}</p>
            <p><a href="{app_url}/realtor/dashboard?tab=agenda" style="color:#085041;font-weight:600">Abrir mi agenda →</a></p>
            """,
        )
        log.info("Visita %s: notificación enviada a %s", visita_id, mask_email(row["email"]))
    except Exception:
        log.exception("Visita %s: notificación al agente %s falló", visita_id, agent_id)


class VisitaRequest(BaseModel):
    listing_url: str = Field(min_length=1, max_length=600)
    nombre: Optional[str] = Field(None, max_length=120)
    telefono: Optional[str] = Field(None, max_length=30)
    fecha_visita: Optional[str] = None  # ISO datetime
    mensaje: Optional[str] = Field(None, max_length=1000)
    # True cuando el inmueble no tiene agente patrocinador de zona → va al buzón interno.
    sin_agente: bool = False
    # Realtor Preferido que el comprador aceptó (id mostrado por la rotación).
    agent_id: Optional[str] = Field(None, pattern=r"^[0-9a-fA-F-]{36}$")
    # Calificación del lead (modelo Zillow paso 2) — todos opcionales: el form los
    # pide sin obligar para no frenar la conversión. Literal valida en el boundary.
    intencion: Optional[Literal["vivir", "invertir"]] = None
    presupuesto: Optional[Literal["<200M", "200-500M", "500-1000M", ">1000M"]] = None
    plazo: Optional[Literal["ya", "1-3m", "3-6m", "explorando"]] = None
    credito: Optional[Literal["contado", "aprobado", "en_tramite", "no"]] = None
    # Autorización de tratamiento de datos: obligatoria si no hay sesión (la cuenta ya la firmó al registrarse).
    habeas_data: bool = False


# Prospecto (#7): resuelve el realtor patrocinador de la zona del inmueble a partir
# del listing_url (staging → barrio_id/comuna → sponsorship vigente). Prioriza
# patrocinio de comuna sobre barrio y al owner de la agencia. Mismo criterio que
# _LISTING_AGENT_ID_SQL (listings.py, slots de visita) pero keyando por url.
_VISITA_ZONA_AGENT_SQL = """
WITH lz AS (
    SELECT l.barrio_id, bc.cd_comuna
    FROM staging.stg_listings_unificado l
    LEFT JOIN analytics.barrios_cd bc ON bc.barrio_id = l.barrio_id
    WHERE l.url = $1
    LIMIT 1
)
SELECT a.id
FROM sponsorship s
JOIN agency_member am ON am.agency_id = s.agency_id
JOIN agent a ON a.id = am.agent_id AND a.estado = 'activo'
JOIN lz ON ((s.zona_nivel = 'barrio' AND s.zona_codigo = lz.barrio_id::text)
         OR (s.zona_nivel = 'comuna' AND s.zona_codigo = lz.cd_comuna::text))
WHERE s.estado = 'activa' AND CURRENT_DATE BETWEEN s.fecha_inicio AND s.fecha_fin
ORDER BY CASE WHEN s.zona_nivel = 'comuna' THEN 0 ELSE 1 END,
         CASE WHEN am.rol::text = 'owner' THEN 0 ELSE 1 END, s.fecha_inicio
LIMIT 1
"""


@router.post("", status_code=201)
@limiter.limit("5/minute")
async def crear_visita(
    request: Request,
    req: VisitaRequest = Body(...),
    user: Optional[dict] = Depends(get_optional_user),
    pool=Depends(get_pool),
):
    if not user:
        from api.consent import exigir_habeas
        exigir_habeas(req.habeas_data)
        from api.consent import registrar_consentimiento
        await registrar_consentimiento(pool, f"tel:{(req.telefono or '').strip()}", 'visita')
    fecha = None
    if req.fecha_visita:
        try:
            fecha = datetime.fromisoformat(req.fecha_visita.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=400, detail="fecha_visita inválida (ISO 8601)")
        if fecha.tzinfo is None:  # sin zona horaria → se interpreta como hora de Colombia (UTC-5)
            fecha = fecha.replace(tzinfo=timezone(timedelta(hours=-5)))
        if fecha < datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="La fecha de la visita debe ser futura")
    if not (req.telefono or "").strip() and not user:
        raise HTTPException(status_code=422, detail="Se requiere un teléfono o iniciar sesión para contactarte")
    async with pool.acquire() as conn:
        # La URL debe ser un inmueble real (listing propio o scrapeado): evita visitas
        # fantasma y que el cliente dispare emails/pushes con URLs inventadas.
        existe = await conn.fetchval(
            "SELECT EXISTS (SELECT 1 FROM listing WHERE id::text = $1) "
            "OR EXISTS (SELECT 1 FROM staging.stg_listings_unificado WHERE url = $1)",
            req.listing_url,
        )
        if not existe:
            raise HTTPException(status_code=404, detail="Inmueble no encontrado")
        # Dedup: mismo inmueble + mismo contacto en la última hora → misma solicitud.
        contacto = (req.telefono or "").strip() or (str(user["id"]) if user else "")
        if contacto:
            previa = await conn.fetchrow(
                "SELECT id FROM visita_solicitud WHERE listing_url = $1 "
                "AND COALESCE(telefono, usuario_id::text, '') = $2 "
                "AND created_at > NOW() - INTERVAL '1 hour' LIMIT 1",
                req.listing_url, contacto,
            )
            if previa:
                return {"id": str(previa["id"]), "estado": "pendiente"}
        # Auto-populate agent_id if listing.id::text matches the url (new listing model)
        agent_id = await conn.fetchval(
            "SELECT agent_id FROM listing WHERE id::text = $1",
            req.listing_url,
        )
        # Prospecto (#7): si no es un listing propio, rutear al realtor PATROCINADOR
        # de la zona del inmueble (barrio → comuna). Así una visita sobre un aviso
        # scrapeado en zona patrocinada igual aterriza en el realtor que paga la zona
        # — sin esto el agent_id quedaba NULL y la visita no le llegaba a nadie.
        if agent_id is None:
            agent_id = await conn.fetchval(_VISITA_ZONA_AGENT_SQL, req.listing_url)
        # Realtor Preferido: el comprador aceptó que el realtor mostrado en la página
        # (rotación de /realtor-preferido/siguiente) lo contacte → el lead va a ese
        # agente. Solo se honra si tiene un slot activo vigente EN LA ZONA del inmueble (no se confía en el cliente; evita steering).
        if agent_id is None and req.agent_id:
            agent_id = await conn.fetchval(
                "SELECT a.id FROM agent a WHERE a.id = $1::uuid AND a.estado::text = 'activo' "
                "AND EXISTS (SELECT 1 FROM realtor_preferido_slot s, "
                "  (SELECT l.barrio_id, bc.cd_comuna FROM staging.stg_listings_unificado l "
                "   LEFT JOIN analytics.barrios_cd bc ON bc.barrio_id = l.barrio_id "
                "   WHERE l.url = $2 LIMIT 1) lz "
                "WHERE s.agent_id = a.id AND s.estado = 'activo' "
                "AND (s.fecha_fin IS NULL OR s.fecha_fin >= CURRENT_DATE) "
                "AND ((s.zona_nivel = 'barrio' AND s.zona_codigo = lz.barrio_id::text) "
                "  OR (s.zona_nivel = 'comuna' AND s.zona_codigo = lz.cd_comuna::text)))",
                req.agent_id, req.listing_url,
            )
        row = await conn.fetchrow(
            """
            INSERT INTO visita_solicitud
                (listing_url, usuario_id, nombre, telefono, fecha_visita, mensaje, agent_id,
                 intencion, presupuesto, plazo, credito)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
            RETURNING id
            """,
            req.listing_url,
            user["id"] if user else None,
            req.nombre or (user or {}).get("nombre"),
            req.telefono,
            fecha,
            req.mensaje,
            agent_id,
            req.intencion,
            req.presupuesto,
            req.plazo,
            req.credito,
        )
        # Lead (capa 4 del funnel): la visita agendada es la señal de lead más
        # fuerte. event_type='visit_request' (no termina en _click/_save → no se
        # confunde con Intención). Ver docs/FUNNEL_B2B.md.
        try:
            await conn.execute(
                """INSERT INTO public.user_events
                       (usuario_id, session_id, event_type, entity_type, entity_id, metadata)
                   VALUES ($1, $2, 'visit_request', 'listing', $3, $4::jsonb)""",
                user["id"] if user else None,
                f"visit-{row['id']}",
                req.listing_url,
                json.dumps({"intencion": req.intencion} if req.intencion else {}),
            )
        except Exception:
            log.warning("visit_request event insert falló (listing=%s)", req.listing_url, exc_info=True)
    # Lead ruteado a un realtor de zona → avisarle que le llegó un comprador
    # (best-effort, fuera de la transacción). Antes el lead solo aparecía en su
    # dashboard si refrescaba; ahora recibe el aviso.
    if agent_id:
        ghl_client.spawn(notificar_visita_al_realtor(str(agent_id), str(row["id"]), pool))
    # Sin agente de zona → notificar al buzón interno (hilo aparte; best-effort).
    # sin_agente lo decide el servidor: solo si no hay agente resuelto (no se confía en el cliente).
    if req.sin_agente and agent_id is None:
        ghl_client.spawn(asyncio.to_thread(_send_visita_email, req, fecha))
    # Push best-effort a GHL como Contact (+ nota). Las visitas también salen por
    # PULL (/api/v1/ghl/leads); un fallo aquí queda en ghl_push_failures y no
    # rompe la solicitud.
    ghl_client.spawn(ghl_client.sync_visita(row["id"]))
    return {"id": str(row["id"]), "estado": "pendiente"}
