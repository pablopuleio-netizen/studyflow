"""API Auditoría Clínica Etapa 3 — solo datos sintéticos QA (demo/test)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .auditoria_motor import (
    catalogo_reglas,
    evaluar_y_materializar,
    listar_hallazgos,
    revisar_hallazgo,
)
from .auditoria_motor.servicio import obtener_hallazgo
from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro

router = APIRouter(prefix="/api/clinical/auditoria-clinica", tags=["auditoria-clinica"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.get("/catalogo")
def get_catalogo(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"reglas": catalogo_reglas(session), "nota": "Umbrales orientativos QA — no requisitos clínicos."}


@router.post("/evaluar")
def post_evaluar(
    payload: dict | None = None,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    body = payload or {}
    return evaluar_y_materializar(
        session,
        ctx.centro_id,
        protocolo=str(body.get("protocolo") or ""),
        participante=str(body.get("participante") or ""),
        actor_id=ctx.usuario_id,
    )


@router.get("/hallazgos")
def get_hallazgos(
    protocolo: str = "",
    participante: str = "",
    categoria: str = "",
    estado_revision: str = "",
    regla_codigo: str = "",
    vigencia: str = "vigente",
    fecha_desde: str = "",
    fecha_hasta: str = "",
    incluir_no_clinicos: bool = False,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    """Lista hallazgos QA. `incluir_no_clinicos` se ignora: Alpha no está habilitado en Etapa 3."""
    del incluir_no_clinicos
    _centro(session, ctx)
    return listar_hallazgos(
        session,
        ctx.centro_id,
        protocolo=protocolo,
        participante=participante,
        categoria=categoria,
        estado_revision=estado_revision,
        regla_codigo=regla_codigo,
        vigencia=vigencia,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )


@router.get("/hallazgos/{hallazgo_id}")
def get_hallazgo(
    hallazgo_id: int,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    try:
        return obtener_hallazgo(session, ctx.centro_id, hallazgo_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/hallazgos/{hallazgo_id}/revision")
def post_revision(
    hallazgo_id: int,
    payload: dict,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    try:
        return revisar_hallazgo(
            session,
            ctx.centro_id,
            hallazgo_id,
            estado_revision=str(payload.get("estado_revision") or ""),
            observaciones=str(payload.get("observaciones") or ""),
            actor_id=ctx.usuario_id,
        )
    except ValueError as exc:
        code = 400 if "estado" in str(exc) else 404
        raise HTTPException(status_code=code, detail=str(exc)) from exc
