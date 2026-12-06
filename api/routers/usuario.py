import logging
from typing import Optional

import hashlib
import hmac
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, field_validator

from api.db import get_pool
from api.dependencies import get_current_user
from api.legal import HABEAS_DATA_VERSION
from api.limiter import limiter

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Models ────────────────────────────────────────────────────────────────────

class OnboardingRequest(BaseModel):
    presupuesto: Optional[str] = None
    presupuesto_min_cop: Optional[int] = None
    presupuesto_max_cop: Optional[int] = None
    objetivo: Optional[str] = None
    perfil_riesgo: Optional[str] = None
    # Extended onboarding fields
    tipo_usuario: Optional[str] = None
    n_unidades: Optional[str] = None
    tipo_gestion: Optional[str] = None
    target_inquilino: Optional[str] = None
    amoblado: Optional[str] = None
    tipo_pago: Optional[str] = None
    horizonte_inversion: Optional[str] = None
    primera_propiedad: Optional[bool] = None
    wants_agent: Optional[bool] = None


class MapConfigRequest(BaseModel):
    zoom_default: Optional[float] = None
    centro_lat: Optional[float] = None
    centro_lng: Optional[float] = None
    capas_visibles: Optional[list[str]] = None
    score_display: Optional[str] = None        # corto/mediano/largo/recomendado
    mostrar_oportunidades: Optional[bool] = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_presupuesto(text: str) -> tuple[Optional[int], Optional[int]]:
    """Parse '$200M-$500M COP' → (200_000_000, 500_000_000). Best-effort."""
    import re
    nums = re.findall(r"\d+", text.replace(".", "").replace(",", ""))
    if len(nums) >= 2:
        return int(nums[0]) * 1_000_000, int(nums[1]) * 1_000_000
    if len(nums) == 1:
        v = int(nums[0]) * 1_000_000
        return v, v
    return None, None


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/perfil")
@limiter.limit("100/minute")
async def get_perfil(request: Request, current_user: dict = Depends(get_current_user)):
    pool = get_pool()
    row = await pool.fetchrow(
        "SELECT * FROM perfil_inversor WHERE usuario_id = $1 ORDER BY id DESC LIMIT 1",
        current_user["id"],
    )
    if row is None:
        return {}
    return dict(row)


@router.post("/onboarding", status_code=201)
@limiter.limit("30/minute")
async def onboarding(request: Request, req: OnboardingRequest, current_user: dict = Depends(get_current_user)):
    pool = get_pool()

    pmin = req.presupuesto_min_cop
    pmax = req.presupuesto_max_cop
    if req.presupuesto and (pmin is None or pmax is None):
        pmin, pmax = _parse_presupuesto(req.presupuesto)

    # Base INSERT — always works, pre- and post-migration
    row = await pool.fetchrow(
        """
        INSERT INTO perfil_inversor
            (usuario_id, presupuesto, presupuesto_min_cop, presupuesto_max_cop, objetivo, perfil_riesgo)
        VALUES ($1, $2, $3, $4, $5, $6)
        ON CONFLICT (usuario_id) DO UPDATE SET
            presupuesto         = EXCLUDED.presupuesto,
            presupuesto_min_cop = EXCLUDED.presupuesto_min_cop,
            presupuesto_max_cop = EXCLUDED.presupuesto_max_cop,
            objetivo            = EXCLUDED.objetivo,
            perfil_riesgo       = EXCLUDED.perfil_riesgo,
            updated_at          = NOW()
        RETURNING *
        """,
        current_user["id"], req.presupuesto, pmin, pmax, req.objetivo, req.perfil_riesgo,
    )

    # Extended fields — only available after migration 0002; silently skipped if not yet applied
    try:
        await pool.execute(
            """
            UPDATE perfil_inversor SET
                tipo_usuario             = $2,
                n_unidades               = $3,
                tipo_gestion             = $4,
                target_inquilino         = $5,
                amoblado                 = $6,
                tipo_pago                = $7,
                horizonte_inversion      = $8,
                primera_propiedad        = $9,
                wants_agent              = $10,
                onboarding_completado_at = NOW()
            WHERE usuario_id = $1
            """,
            current_user["id"],
            req.tipo_usuario, req.n_unidades, req.tipo_gestion, req.target_inquilino,
            req.amoblado, req.tipo_pago, req.horizonte_inversion,
            req.primera_propiedad, req.wants_agent,
        )
        if req.wants_agent:
            await pool.execute(
                "INSERT INTO leads (usuario_id) VALUES ($1) ON CONFLICT (usuario_id) DO NOTHING",
                current_user["id"],
            )
    except Exception:
        logger.warning("onboarding: excepción suprimida (best-effort)", exc_info=True)
        pass  # migration 0002 not yet applied in this environment

    return dict(row)


@router.put("/perfil")
@limiter.limit("30/minute")
async def update_perfil(request: Request, req: OnboardingRequest, current_user: dict = Depends(get_current_user)):
    return await onboarding(request, req, current_user)


@router.get("/configuracion_mapa")
@limiter.limit("100/minute")
async def get_map_config(request: Request, current_user: dict = Depends(get_current_user)):
    pool = get_pool()
    row = await pool.fetchrow(
        "SELECT * FROM configuracion_mapa WHERE usuario_id = $1", current_user["id"]
    )
    if row is None:
        return {
            "usuario_id": current_user["id"],
            "zoom_default": 12,
            "centro_lat": 6.2442,
            "centro_lng": -75.5812,
            "capas_visibles": ["scores"],
            "score_display": "recomendado",
            "mostrar_oportunidades": False,
        }
    return dict(row)


@router.put("/configuracion_mapa")
@limiter.limit("30/minute")
async def update_map_config(request: Request, req: MapConfigRequest, current_user: dict = Depends(get_current_user)):
    pool = get_pool()
    row = await pool.fetchrow(
        """
        INSERT INTO configuracion_mapa
            (usuario_id, zoom_default, centro_lat, centro_lng, capas_visibles, score_display, mostrar_oportunidades)
        VALUES ($1, $2, $3, $4, $5, $6, $7)
        ON CONFLICT (usuario_id) DO UPDATE SET
            zoom_default          = COALESCE($2, configuracion_mapa.zoom_default),
            centro_lat            = COALESCE($3, configuracion_mapa.centro_lat),
            centro_lng            = COALESCE($4, configuracion_mapa.centro_lng),
            capas_visibles        = COALESCE($5, configuracion_mapa.capas_visibles),
            score_display         = COALESCE($6, configuracion_mapa.score_display),
            mostrar_oportunidades = COALESCE($7, configuracion_mapa.mostrar_oportunidades),
            updated_at            = NOW()
        RETURNING *
        """,
        current_user["id"],
        req.zoom_default, req.centro_lat, req.centro_lng,
        req.capas_visibles, req.score_display, req.mostrar_oportunidades,
    )
    return dict(row)


# ── Newsletter / Suscribirse ──────────────────────────────────────────────────

class SuscribirseIn(BaseModel):
    nombre: str
    apellido: Optional[str] = None
    email: EmailStr
    barrio_id: Optional[int] = None
    intereses: Optional[str] = None
    newsletter_activo: bool = True
    habeas_data: bool = False       # autorización tratamiento de datos (obligatoria)
    consent_whatsapp: bool = False  # canal WhatsApp (opcional)

    @field_validator("email")
    @classmethod
    def _normalizar_email(cls, v: str) -> str:
        return v.strip().lower()


# ── Double opt-in + baja del newsletter (Ley 1581) ────────────────────────────
# Token sin estado: HMAC(JWT_SECRET, "<propósito>:<email>"). El enlace de confirmación
# prueba que el titular controla el correo (consentimiento verificable); el de baja va
# en CADA envío del newsletter (usar `newsletter_baja_url`).

def _news_token(proposito: str, email: str) -> str:
    key = os.environ["JWT_SECRET"].encode()
    return hmac.new(key, f"{proposito}:{email.strip().lower()}".encode(), hashlib.sha256).hexdigest()


def newsletter_baja_url(email: str) -> str:
    from urllib.parse import quote
    base = os.getenv("API_PUBLIC_URL", os.getenv("APP_URL", "https://medellin.social")).rstrip("/")
    return f"{base}/api/v1/usuario/newsletter/baja?e={quote(email.strip().lower())}&t={_news_token('baja', email)}"


def _news_confirm_url(email: str) -> str:
    from urllib.parse import quote
    base = os.getenv("API_PUBLIC_URL", os.getenv("APP_URL", "https://medellin.social")).rstrip("/")
    return f"{base}/api/v1/usuario/newsletter/confirmar?e={quote(email.strip().lower())}&t={_news_token('confirmar', email)}"


async def _enviar_confirmacion_newsletter(email: str, nombre: Optional[str]) -> None:
    try:
        from api.utils.email import esc, send_email
        await send_email(
            email,
            "Confirma tu suscripción a Medellín Social",
            f"""<h3>Confirma tu suscripción</h3>
            <p>Hola {esc(nombre or '')}, recibimos una solicitud para enviarte el newsletter de Medellín Social.
            Al confirmar autorizas el tratamiento de tus datos conforme a nuestra
            <a href="{os.getenv('APP_URL', 'https://medellin.social')}/politica-privacidad">Política de Tratamiento de Datos</a> (Ley 1581 de 2012).</p>
            <p><a href="{_news_confirm_url(email)}" style="color:#085041;font-weight:600">Sí, confirmar mi suscripción →</a></p>
            <p style="color:#777;font-size:12px">Si no fuiste tú, ignora este correo: no te suscribiremos.</p>""",
        )
    except Exception:
        logger.exception("newsletter: confirmación no enviada")


def _pagina(msg: str) -> HTMLResponse:
    return HTMLResponse(f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                        f'<body style="font-family:system-ui;max-width:480px;margin:15vh auto;padding:0 16px;text-align:center">'
                        f'<h2>{msg}</h2><p><a href="/">Medellín Social</a></p></body>')


@router.get("/newsletter/confirmar", include_in_schema=False)
@limiter.limit("20/minute")
async def newsletter_confirmar(request: Request, e: str, t: str, pool=Depends(get_pool)):
    if not hmac.compare_digest(t, _news_token("confirmar", e)):
        return HTMLResponse("Enlace inválido", status_code=400)
    await pool.execute(
        "UPDATE public.usuarios SET newsletter_activo = TRUE, habeas_data_aceptado = TRUE, "
        "habeas_data_fecha = COALESCE(habeas_data_fecha, NOW()), "
        "habeas_data_version = COALESCE(habeas_data_version, $2) WHERE email = $1",
        e.strip().lower(), HABEAS_DATA_VERSION,
    )
    return _pagina("¡Suscripción confirmada!")


@router.get("/newsletter/baja", include_in_schema=False)
@limiter.limit("20/minute")
async def newsletter_baja(request: Request, e: str, t: str, pool=Depends(get_pool)):
    if not hmac.compare_digest(t, _news_token("baja", e)):
        return HTMLResponse("Enlace inválido", status_code=400)
    await pool.execute("UPDATE public.usuarios SET newsletter_activo = FALSE WHERE email = $1", e.strip().lower())
    return _pagina("Listo: ya no recibirás el newsletter.")


class SuscribirseOut(BaseModel):
    # Uniform on purpose: no `nuevo` / `usuario_id` (account-existence oracle).
    success: bool


@router.post("/suscribirse", response_model=SuscribirseOut)
@limiter.limit("5/minute")
async def suscribirse(request: Request, body: SuscribirseIn, pool=Depends(get_pool)):
    # Ley 1581/2012: autorización previa y expresa. Fuera del try (HTTPException
    # es Exception → el except de abajo la volvería un 500 genérico).
    if not body.habeas_data:
        raise HTTPException(
            status_code=422,
            detail="Debes aceptar la política de tratamiento de datos para suscribirte.",
        )
    try:
        # Hash up front on every call so new-vs-existing email cost the same time.
        import bcrypt
        import secrets
        hashed = bcrypt.hashpw(secrets.token_urlsafe(16).encode(), bcrypt.gensalt()).decode()
        existing = await pool.fetchrow(
            "SELECT id FROM public.usuarios WHERE email = $1", body.email
        )
        if existing:
            await pool.execute(
                """
                UPDATE public.usuarios SET
                    -- fill-only: un anónimo no puede dar de baja, suscribir ni
                    -- cambiar preferencias de una cuenta ajena (newsletter_activo
                    -- NO se toca; el titular lo gestiona logueado).
                    newsletter_barrio_id = COALESCE(newsletter_barrio_id, $3),
                    newsletter_intereses = CASE WHEN newsletter_intereses IS NULL AND $4::text IS NOT NULL
                                               THEN ARRAY[$4::text]
                                               ELSE newsletter_intereses END,
                    -- fill-only: este endpoint es público/sin auth, no debe pisar
                    -- nombre/apellido de una cuenta ya existente (overwrite anónimo).
                    nombre               = COALESCE(nombre, $5),
                    apellido             = COALESCE(apellido, $6)
                    -- Consentimiento NO se sella aquí: es un endpoint anónimo y
                    -- sellar habeas_data sobre una cuenta ajena fabricaría una
                    -- autorización (peor que no tenerla para una auditoría Ley 1581).
                    -- El titular lo otorga en el alta nueva (INSERT) o logueado.
                WHERE id = $1 AND $2::bool IS NOT NULL
                """,
                existing["id"], body.newsletter_activo, body.barrio_id,
                body.intereses, body.nombre, body.apellido,
            )
            if body.newsletter_activo:  # double opt-in también para cuentas existentes
                import asyncio
                asyncio.create_task(_enviar_confirmacion_newsletter(body.email, body.nombre))
            return SuscribirseOut(success=True)

        row = await pool.fetchrow(
            """
            INSERT INTO public.usuarios
                (email, password_hash, nombre, apellido, rol,
                 newsletter_activo, newsletter_barrio_id, newsletter_intereses, fecha_suscripcion,
                 habeas_data_aceptado, habeas_data_fecha, habeas_data_version, consent_whatsapp)
            VALUES ($1, $2, $3, $4, 'usuario', $5, $6,
                    CASE WHEN $7::text IS NOT NULL THEN ARRAY[$7::text] ELSE NULL END,
                    NOW(), FALSE, NULL, $8, $9)
            RETURNING id
            """,
            body.email, hashed, body.nombre, body.apellido,
            False, body.barrio_id, body.intereses,  # inactivo hasta que el titular confirme (consentimiento no verificado)
            HABEAS_DATA_VERSION, body.consent_whatsapp,
        )
        import asyncio
        asyncio.create_task(_enviar_confirmacion_newsletter(body.email, body.nombre))
        return SuscribirseOut(success=True)
    except Exception:
        logger.exception("Error inesperado")
        raise HTTPException(status_code=500, detail="Error interno del servidor")
