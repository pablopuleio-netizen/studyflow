from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .auditoria import correspondencias, deteccion, evaluaciones_ficticias, guardar_correspondencia, guardar_evaluacion_ficticia, historial, historial_hallazgo, revisar_hallazgo, sesion_agenda, supervision, tablero, verificar_simulada
from .secuencia import borrador
from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro

router = APIRouter(prefix="/api/clinical/auditoria", tags=["auditoria"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.get("/sesion")
def leer_sesion(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return sesion_agenda(session, ctx.centro_id, ctx.usuario_id)


@router.get("/correspondencias")
def listar(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return correspondencias(session, ctx.centro_id)


@router.post("/correspondencias")
def guardar(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return guardar_correspondencia(session, ctx.centro_id, ctx.usuario_id, str(payload.get("id_externo") or ""), int(payload.get("usuario_id") or 0))


@router.get("/correspondencias/{id_externo}/historial")
def cambios(id_externo: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return historial(session, ctx.centro_id, id_externo)


@router.get("/deteccion")
def controles(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return deteccion(session, ctx.centro_id, ctx.usuario_id)


@router.get("/evaluaciones-ficticias")
def listar_ficticias(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return evaluaciones_ficticias(session, ctx.centro_id, ctx.usuario_id)


@router.post("/evaluaciones-ficticias")
def guardar_ficticia(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    if "texto" in payload or "evolucion" in payload:
        raise HTTPException(status_code=422, detail="no se guarda el texto del caso")
    return guardar_evaluacion_ficticia(session, ctx.centro_id, ctx.usuario_id, str(payload.get("caso_id") or ""), str(payload.get("juicio") or ""))


@router.post("/verificacion")
def verificar(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return verificar_simulada(session, ctx.centro_id, payload)


@router.get("/supervision")
def panel_pi(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return supervision(session, ctx.centro_id, ctx.usuario_id)


@router.post("/hallazgos/{hallazgo_id}")
def revisar(hallazgo_id: int, payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return revisar_hallazgo(session, ctx.centro_id, ctx.usuario_id, hallazgo_id, str(payload.get("estado") or ""), str(payload.get("observacion") or ""))


@router.get("/hallazgos/{hallazgo_id}/historial")
def historia(hallazgo_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return historial_hallazgo(session, ctx.centro_id, ctx.usuario_id, hallazgo_id)


@router.get("/secuencia")
def secuencia(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return borrador()


@router.get("/tablero")
def panel(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return tablero(session, ctx.centro_id, ctx.usuario_id)
