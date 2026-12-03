from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .alpha_import import ImportacionRechazada, importar_estructura
from .alpha_paquete import preparar_paquete
from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro
from .models import (
    Centro,
    EventoAuditoria,
    Formulario,
    Importacion,
    MatrizVersion,
    MatrizVisita,
    Protocolo,
    ReferenciaExterna,
)

router = APIRouter(prefix="/api/clinical", tags=["clinical"])


def _centro(session: Session, ctx: ContextoCentro) -> Centro:
    fijar_centro(session, ctx.centro_id)
    centro = session.get(Centro, ctx.centro_id)
    if centro is None:
        raise HTTPException(status_code=403, detail="el centro no existe")
    return centro


@router.post("/import/alpha/estructura")
def importar_alpha(
    payload: dict,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_centro),
    dry_run: bool = False,
):
    centro = _centro(session, ctx)
    try:
        paquete = preparar_paquete(payload)
    except ImportacionRechazada as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    pedido = paquete.get("centro") or (paquete.get("centros") or [None])[0] or {}
    if pedido.get("codigo") and pedido.get("codigo") != centro.codigo:
        raise HTTPException(status_code=403, detail="el centro del archivo no es el del usuario")
    if paquete.get("numero_de_centro") and str(paquete["numero_de_centro"]) != centro.codigo:
        raise HTTPException(status_code=403, detail="el centro del archivo no es el del usuario")
    cuerpo = dict(paquete)
    cuerpo["centro"] = {"codigo": centro.codigo, "nombre": centro.nombre, "numero_de_centro": pedido.get("numero_de_centro") or ""}
    cuerpo["centros"] = [cuerpo["centro"]]
    try:
        resultado = importar_estructura(session, cuerpo)
    except ImportacionRechazada as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if dry_run:
        session.rollback()
        resultado["dry_run"] = True
    return resultado


@router.get("/protocolos")
def listar_protocolos(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    filas = session.scalars(select(Protocolo).where(Protocolo.centro_id == ctx.centro_id)).all()
    return [{"id": fila.id, "codigo": fila.codigo, "centro_id": fila.centro_id} for fila in filas]


@router.get("/protocolos/{protocolo_id}")
def leer_protocolo(protocolo_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    fila = session.get(Protocolo, protocolo_id)
    if fila is None or fila.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="protocolo no encontrado")
    return {"id": fila.id, "codigo": fila.codigo, "centro_id": fila.centro_id}


@router.get("/matrices")
def listar_matrices(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    filas = session.scalars(
        select(MatrizVisita).join(Protocolo).where(Protocolo.centro_id == ctx.centro_id)
    ).all()
    return [{"id": fila.id, "protocolo_id": fila.protocolo_id, "codigo_logico": fila.codigo_logico} for fila in filas]


@router.get("/formularios")
def listar_formularios(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    filas = session.scalars(
        select(Formulario)
        .join(MatrizVersion)
        .join(MatrizVisita)
        .join(Protocolo)
        .where(Protocolo.centro_id == ctx.centro_id)
    ).all()
    return [{"id": fila.id, "titulo": fila.titulo} for fila in filas]


@router.get("/importaciones")
def listar_importaciones(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    filas = session.scalars(select(Importacion).where(Importacion.centro_id == ctx.centro_id)).all()
    return [{"id": fila.id, "centro_id": fila.centro_id, "estado": fila.estado} for fila in filas]


@router.get("/referencias")
def listar_referencias(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    filas = session.scalars(select(ReferenciaExterna).where(ReferenciaExterna.centro_id == ctx.centro_id)).all()
    return [{"id": fila.id, "tipo": fila.tipo, "id_externo": fila.id_externo, "centro_id": fila.centro_id} for fila in filas]


@router.get("/auditoria")
def listar_auditoria(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    filas = session.scalars(select(EventoAuditoria).where(EventoAuditoria.centro_id == ctx.centro_id)).all()
    return [{"id": fila.id, "entidad": fila.entidad, "centro_id": fila.centro_id} for fila in filas]
