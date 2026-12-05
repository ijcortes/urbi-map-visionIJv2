"""Consentimiento de habeas data para formularios sin cuenta (Ley 1581/2012, G4)."""
from fastapi import HTTPException

from api.legal import HABEAS_DATA_VERSION

_MSG = "Debes aceptar la Política de Tratamiento de Datos para continuar."


def exigir_habeas(aceptado: bool) -> None:
    if not aceptado:
        raise HTTPException(status_code=422, detail=_MSG)


async def registrar_consentimiento(pool, email: str | None, origen: str) -> None:
    """Deja prueba de la autorización. Nunca rompe el formulario: si falla, se loguea."""
    if not email:
        return
    try:
        await pool.execute(
            "INSERT INTO public.consentimiento_datos (email, origen, version) VALUES ($1, $2, $3)",
            email.strip().lower(), origen, HABEAS_DATA_VERSION,
        )
    except Exception:
        import logging
        logging.getLogger(__name__).exception("No se pudo registrar el consentimiento (%s)", origen)
