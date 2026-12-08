"""API de extracción Alpha. Solo escribe en studyflow_alpha."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clinical.contexto import ContextoCentro, contexto_centro, sesion_clinica
from app.clinical.models import Asignacion, Rol

from .database import sesion_alpha
from .mapa_claves import listar_mapas, mapa_de_corrida, resumen_mapas
from .paquete import PaqueteRechazado
from .servicio import descargar_corrida, detalle_corrida, guardar_estructura, listar_corridas

router = APIRouter(prefix="/api/alpha-raw", tags=["alpha-raw"])

ROLES_EXTRACCION = {"administrador", "coordinador"}


def _exigir_rol_extraccion(session: Session, ctx: ContextoCentro) -> None:
    filas = session.scalars(
        select(Rol.codigo)
        .join(Asignacion, Asignacion.rol_id == Rol.id)
        .where(
            Asignacion.usuario_id == ctx.usuario_id,
            Asignacion.hasta.is_(None),
            Asignacion.centro_id == ctx.centro_id,
        )
    ).all()
    codigos = {str(codigo).casefold() for codigo in filas if codigo}
    if not codigos.intersection(ROLES_EXTRACCION):
        raise HTTPException(status_code=403, detail="solo administrador o coordinador pueden guardar extracciones Alpha")


@router.post("/estructura")
def post_estructura(
    payload: dict,
    request: Request,
    session_clinica: Session = Depends(sesion_clinica),
    session_alpha: Session = Depends(sesion_alpha),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _exigir_rol_extraccion(session_clinica, ctx)
    origen = str((payload or {}).get("origen") or request.headers.get("X-Origen") or "extension")
    cuerpo = payload.get("paquete") if isinstance(payload.get("paquete"), dict) else payload
    try:
        resultado = guardar_estructura(
            session_alpha,
            cuerpo,
            usuario_studyflow_id=ctx.usuario_id,
            origen=origen,
        )
        session_alpha.commit()
    except PaqueteRechazado as exc:
        session_alpha.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception:
        session_alpha.rollback()
        raise
    return resultado


@router.get("/corridas")
def get_corridas(
    protocolo: str | None = None,
    session_clinica: Session = Depends(sesion_clinica),
    session_alpha: Session = Depends(sesion_alpha),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _exigir_rol_extraccion(session_clinica, ctx)
    return {"corridas": listar_corridas(session_alpha, protocolo)}


@router.get("/corridas/{corrida_id}")
def get_corrida(
    corrida_id: int,
    session_clinica: Session = Depends(sesion_clinica),
    session_alpha: Session = Depends(sesion_alpha),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _exigir_rol_extraccion(session_clinica, ctx)
    detalle = detalle_corrida(session_alpha, corrida_id)
    if detalle is None:
        raise HTTPException(status_code=404, detail="corrida no encontrada")
    return detalle


@router.get("/corridas/{corrida_id}/paquete")
def get_paquete(
    corrida_id: int,
    session_clinica: Session = Depends(sesion_clinica),
    session_alpha: Session = Depends(sesion_alpha),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _exigir_rol_extraccion(session_clinica, ctx)
    paquete = descargar_corrida(session_alpha, corrida_id)
    if paquete is None:
        raise HTTPException(status_code=404, detail="corrida no encontrada")
    return paquete


@router.get("/mapa-claves")
def get_mapa_claves(
    protocolo: str | None = None,
    session_clinica: Session = Depends(sesion_clinica),
    session_alpha: Session = Depends(sesion_alpha),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    """Última extracción por protocolo con campos clave detectados."""
    _exigir_rol_extraccion(session_clinica, ctx)
    mapas = listar_mapas(session_alpha, protocolo)
    return {"resumen": resumen_mapas(mapas), "mapas": mapas}


@router.get("/mapa-claves/corridas/{corrida_id}")
def get_mapa_corrida(
    corrida_id: int,
    session_clinica: Session = Depends(sesion_clinica),
    session_alpha: Session = Depends(sesion_alpha),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _exigir_rol_extraccion(session_clinica, ctx)
    mapa = mapa_de_corrida(session_alpha, corrida_id)
    if mapa is None:
        raise HTTPException(status_code=404, detail="corrida no encontrada")
    return mapa
