"""API de inventario Alpha y sincronización histórica (vía extensión)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .contexto import ContextoCentro, contexto_centro, contexto_extension, sesion_clinica
from .database import fijar_centro
from .catalogo_alpha import buscar as buscar_catalogo
from .estadisticas import enriquecer_catalogo
from .inventario_alpha import cobertura_vs_inventario, registrar_inventario, ultimo_inventario
from . import sincronizacion as sync

router = APIRouter(prefix="/api/clinical/sincronizacion", tags=["sincronizacion"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.get("/catalogo")
def get_catalogo(
    q: str = "",
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_extension),
):
    """Protocolos ya descargados de Alpha. La extensión resuelve el id sin listar todo el centro."""
    _centro(session, ctx)
    protocolos = enriquecer_catalogo(session, ctx.centro_id, buscar_catalogo(session, ctx.centro_id, q))
    return {"q": q or None, "protocolos": protocolos, "total": len(protocolos)}


@router.post("/inventario")
def post_inventario(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_extension)):
    """Recibe inventario leído por la extensión. No importa variables clínicas."""
    _centro(session, ctx)
    try:
        return registrar_inventario(session, ctx.centro_id, payload, usuario_id=ctx.usuario_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/inventario")
def get_inventario(
    protocolo: str = "",
    participante: str = "",
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_extension),
):
    _centro(session, ctx)
    return {
        "inventario": ultimo_inventario(session, ctx.centro_id, protocolo, participante),
        "cobertura": cobertura_vs_inventario(session, ctx.centro_id, protocolo, participante),
    }


@router.post("")
def post_iniciar(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    try:
        return sync.iniciar(
            session,
            ctx.centro_id,
            alcance=str(payload.get("alcance") or ""),
            protocolo=str(payload.get("protocolo") or ""),
            participante=str(payload.get("participante") or ""),
            usuario_id=ctx.usuario_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("")
def get_estado(
    sync_id: int | None = None,
    alcance: str = "",
    protocolo: str = "",
    participante: str = "",
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
):
    _centro(session, ctx)
    try:
        return sync.estado(session, ctx.centro_id, sync_id, alcance, protocolo, participante)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{sync_id}/cancelar")
def post_cancelar(sync_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    try:
        return sync.cancelar(session, ctx.centro_id, sync_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{sync_id}/reanudar")
def post_reanudar(sync_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_extension)):
    """Reanudación desde UI o extensión (cookie o X-Usuario-Id)."""
    _centro(session, ctx)
    try:
        return sync.reanudar(session, ctx.centro_id, sync_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/extension/heartbeat")
def post_heartbeat(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_extension)):
    _centro(session, ctx)
    return sync.heartbeat_extension(session, ctx.centro_id)


@router.post("/extension/tomar")
def post_tomar(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_extension)):
    _centro(session, ctx)
    trabajo = sync.tomar_trabajo(session, ctx.centro_id)
    return {"trabajo": trabajo}


@router.post("/{sync_id}/progreso")
def post_progreso(
    sync_id: int,
    payload: dict,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_extension),
):
    _centro(session, ctx)
    try:
        return sync.actualizar_progreso(session, ctx.centro_id, sync_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{sync_id}/reclasificar-identidad")
def post_reclasificar_identidad(
    sync_id: int,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_extension),
):
    """Revisa códigos sponsor→Alpha ID en histórico sin borrar ni fusionar filas."""
    _centro(session, ctx)
    return sync.reclasificar_identidad_historico(session, ctx.centro_id, sync_id)
