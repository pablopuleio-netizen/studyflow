from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro
from .laboratorio import alertas_de, escalar, incorporar, marcar_archivo, recibir_puente, revisar, vincular_correspondencia
from .models import Participante, SeguimientoLaboratorio, VisitaEjecucion

router = APIRouter(prefix="/api/clinical/laboratorio", tags=["laboratorio"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.post("/puente")
def puente(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return recibir_puente(session, ctx.centro_id, ctx.usuario_id, payload)


@router.post("/correspondencias")
def correspondencia(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    fila = vincular_correspondencia(session, ctx.centro_id, ctx.usuario_id, str(payload.get("id_externo") or ""), int(payload.get("usuario_id") or 0))
    return {"id_externo": fila.id_externo, "usuario_id": fila.usuario_id}


@router.post("/resultados")
def recibir(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    visita = session.get(VisitaEjecucion, int(payload.get("visita_id") or 0))
    if visita is None or visita.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="visita no encontrada")
    participante = session.get(Participante, visita.participante_id)
    recibido = datetime.fromisoformat(str(payload.get("recibido_en")))
    fila = incorporar(session, visita, participante.protocolo_id, str(payload.get("informe_ref") or ""), recibido, ctx.usuario_id)
    return _vista(fila)


@router.post("/resultados/{seguimiento_id}/archivo")
def archivo(seguimiento_id: int, payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    fila = _propio(session, seguimiento_id, ctx.centro_id)
    marcar_archivo(session, fila, payload.get("validado") is True, ctx.usuario_id)
    return _vista(fila)


@router.post("/resultados/{seguimiento_id}/revision")
def revision(seguimiento_id: int, payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    fila = _propio(session, seguimiento_id, ctx.centro_id)
    revisar(session, fila, ctx.usuario_id, datetime.fromisoformat(str(payload.get("fecha"))), str(payload.get("significancia") or ""))
    return _vista(fila)


@router.post("/escalar")
def correr_escalamiento(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"creadas": escalar(session, datetime.fromisoformat(str(payload.get("ahora"))))}


@router.get("/alertas")
def alertas(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return [{"id": item.id, "seguimiento_id": item.seguimiento_id, "motivo": item.motivo} for item in alertas_de(session, ctx.centro_id, ctx.usuario_id)]


def _propio(session: Session, seguimiento_id: int, centro_id: int) -> SeguimientoLaboratorio:
    fila = session.get(SeguimientoLaboratorio, seguimiento_id)
    if fila is None or fila.centro_id != centro_id:
        raise HTTPException(status_code=404, detail="seguimiento no encontrado")
    return fila


def _vista(fila: SeguimientoLaboratorio) -> dict:
    return {
        "id": fila.id,
        "participante_id": fila.participante_id,
        "protocolo_id": fila.protocolo_id,
        "visita_id": fila.visita_id,
        "informe_ref": fila.informe_ref,
        "medico_id": fila.medico_id,
        "archivo_validado": fila.archivo_validado,
        "significancia": fila.significancia,
        "revisado_por": fila.revisado_por,
    }
