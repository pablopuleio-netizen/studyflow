from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro
from .estadisticas import listado_pacientes, listar_opciones, paciente_360, series

router = APIRouter(prefix="/api/clinical/estadisticas", tags=["estadisticas"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.get("/opciones")
def get_opciones(
    protocolo: str = "",
    incluir_no_clinicos: bool = False,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    return listar_opciones(session, ctx.centro_id, protocolo, incluir_no_clinicos=incluir_no_clinicos)


@router.get("/pacientes")
def get_pacientes(
    protocolo: str = "",
    q: str = "",
    incluir_no_clinicos: bool = False,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    return listado_pacientes(session, ctx.centro_id, protocolo, q, incluir_no_clinicos=incluir_no_clinicos)


@router.get("/paciente")
def get_paciente_360(
    participante: str,
    protocolo: str,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    if not participante.strip() or not protocolo.strip():
        raise HTTPException(status_code=400, detail="faltan participante y protocolo")
    _centro(session, ctx)
    return paciente_360(session, ctx.centro_id, participante.strip(), protocolo.strip())


@router.get("")
def get_series(participante: str, protocolo: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    if not participante.strip() or not protocolo.strip():
        raise HTTPException(status_code=400, detail="faltan participante y protocolo")
    _centro(session, ctx)
    return series(session, ctx.centro_id, participante.strip(), protocolo.strip())
