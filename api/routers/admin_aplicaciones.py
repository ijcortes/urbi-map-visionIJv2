"""G11: cola admin de aplicaciones (embajador/afiliado/pasantía)."""
from typing import Literal, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from api.db import get_pool
from api.limiter import limiter
from api.routers.admin import _audit, require_admin
from api.services import aplicaciones_service as svc

router = APIRouter()


class RechazoIn(BaseModel):
    motivo: str = Field(min_length=3, max_length=500)


@router.get("/aplicaciones")
@limiter.limit("60/minute")
async def listar_aplicaciones(
    request: Request,
    tipo: Optional[Literal["embajador", "afiliado", "pasante"]] = Query(None),
    estado: Optional[Literal["nuevo", "revisando", "aprobado", "rechazado"]] = Query(None),
    admin: dict = Depends(require_admin),
):
    items = await svc.listar(get_pool(), tipo, estado)
    return {"total": len(items), "aplicaciones": items}


@router.post("/aplicaciones/{fuente}/{app_id}/aprobar")
@limiter.limit("30/minute")
async def aprobar_aplicacion(request: Request, fuente: Literal["referidor", "pasantia"], app_id: int,
                             admin: dict = Depends(require_admin)):
    pool = get_pool()
    if fuente == "referidor":
        res = await svc.aprobar_referidor(pool, app_id, admin["email"])
    else:
        res = await svc.resolver_pasantia(pool, app_id, "aprobado", None, admin["email"])
    await _audit(pool, admin, f"aprobar_aplicacion_{fuente}", "aplicacion", str(app_id), None, request)
    return res


@router.post("/aplicaciones/{fuente}/{app_id}/rechazar")
@limiter.limit("30/minute")
async def rechazar_aplicacion(request: Request, fuente: Literal["referidor", "pasantia"], app_id: int,
                              body: RechazoIn = Body(...), admin: dict = Depends(require_admin)):
    pool = get_pool()
    if fuente == "referidor":
        res = await svc.rechazar_referidor(pool, app_id, body.motivo, admin["email"])
    else:
        res = await svc.resolver_pasantia(pool, app_id, "rechazado", body.motivo, admin["email"])
    await _audit(pool, admin, f"rechazar_aplicacion_{fuente}", "aplicacion", str(app_id),
                 {"motivo": body.motivo}, request)
    return res
