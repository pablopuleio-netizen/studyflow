"""API Etapa 4A — resultados de laboratorio históricos (separada del lab operativo de archivos)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro
from .laboratorio_catalogo import listar_analitos, meta
from .laboratorio_resultados import (
    incorporar_lote,
    listar_resultados,
    paciente_laboratorio,
    revisiones_de,
    serializar,
    serie_parametro,
)

router = APIRouter(prefix="/api/clinical/laboratorio-historico", tags=["laboratorio-historico"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.get("/catalogo")
def catalogo(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"meta": meta(), "analitos": listar_analitos(priorizar=True)}


@router.get("/resultados")
def resultados(
    protocolo: str = Query(""),
    participante: str = Query(""),
    parametro: str = Query(""),
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    filas = listar_resultados(
        session,
        ctx.centro_id,
        protocolo=protocolo,
        participante=participante,
        parametro_codigo=parametro,
    )
    return {"total": len(filas), "resultados": [serializar(f) for f in filas]}


@router.post("/resultados")
def cargar_resultados(
    payload: dict,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    """Importación batch sintéticas QA. No consulta Alpha ni reanuda sincronizaciones."""
    _centro(session, ctx)
    items = payload.get("items") if isinstance(payload.get("items"), list) else [payload]
    try:
        resumen = incorporar_lote(session, ctx.centro_id, items, actor_id=ctx.usuario_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return resumen


@router.get("/series")
def series(
    participante: str = Query(...),
    protocolo: str = Query(...),
    parametro: str = Query(...),
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    return serie_parametro(session, ctx.centro_id, participante, protocolo, parametro)


@router.get("/paciente-360")
def lab_360(
    participante: str = Query(...),
    protocolo: str = Query(...),
    parametro: str = Query(""),
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    return paciente_laboratorio(
        session,
        ctx.centro_id,
        participante,
        protocolo,
        parametro=parametro or None,
    )


@router.get("/resultados/{resultado_id}/revisiones")
def revisiones(
    resultado_id: int,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    data = revisiones_de(session, ctx.centro_id, resultado_id)
    if data is None:
        raise HTTPException(status_code=404, detail="resultado no encontrado")
    return data
