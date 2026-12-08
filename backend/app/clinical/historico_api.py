from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .contexto import ContextoCentro, contexto_centro, contexto_extension, sesion_clinica
from .database import fijar_centro
from .historico import (
    cerrar_visita,
    consultar,
    cobertura,
    encolar,
    importar_capturas,
    listar_revisiones,
    opciones,
    progreso,
    tomar_siguiente,
)
from .historico import _filas_cola

router = APIRouter(prefix="/api/clinical/historico", tags=["historico"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.get("/opciones")
def listar_opciones(protocolo: str = "", session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return opciones(session, ctx.centro_id, protocolo)


@router.get("/cobertura")
def ver_cobertura(
    protocolo: str = "",
    participante: str = "",
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    return cobertura(session, ctx.centro_id, protocolo, participante)


@router.get("/mediciones/{medicion_id}/revisiones")
def ver_revisiones(
    medicion_id: int,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    """Solo lectura. Las revisiones son append-only y no se editan por API."""
    _centro(session, ctx)
    return listar_revisiones(session, ctx.centro_id, medicion_id)


@router.get("")
def leer(participante: str, protocolo: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    if not participante.strip() or not protocolo.strip():
        raise HTTPException(status_code=400, detail="faltan participante y protocolo")
    _centro(session, ctx)
    return consultar(session, ctx.centro_id, participante.strip(), protocolo.strip())


@router.post("/cola")
def abrir_cola(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_extension)):
    _centro(session, ctx)
    protocolo = str(payload.get("protocolo") or "").strip()
    participante = str(payload.get("participante") or "").strip()
    if not protocolo or not participante:
        raise HTTPException(status_code=400, detail="faltan participante y protocolo")
    return encolar(session, ctx.centro_id, protocolo, participante, list(payload.get("visitas") or []))


@router.get("/cola")
def ver_cola(participante: str, protocolo: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return progreso(_filas_cola(session, ctx.centro_id, protocolo, participante))


@router.post("/cola/siguiente")
def siguiente(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_extension)):
    _centro(session, ctx)
    visita = tomar_siguiente(session, ctx.centro_id, str(payload.get("protocolo") or ""), str(payload.get("participante") or ""))
    return {"visita": visita}


@router.post("/captura")
def captura(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_extension)):
    """Recibe valores ya leídos. No llama a Alpha. Una captura parcial no borra las otras secciones."""
    _centro(session, ctx)
    informe = importar_capturas(session, ctx.centro_id, [payload], usuario_id=ctx.usuario_id)
    estado = "parcial" if payload.get("parcial") is True else "lista"
    avance = cerrar_visita(
        session, ctx.centro_id, str(payload.get("protocolo") or ""), str(payload.get("participante") or ""),
        str(payload.get("visita_id") or ""), estado,
    )
    return {**informe, **avance}


@router.post("/cola/fallo")
def fallo(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_extension)):
    _centro(session, ctx)
    return cerrar_visita(
        session, ctx.centro_id, str(payload.get("protocolo") or ""), str(payload.get("participante") or ""),
        str(payload.get("visita_id") or ""), "error", str(payload.get("error") or ""),
    )
