from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from .contexto import contexto_centro, sesion_clinica, ContextoCentro
from .sesion_piloto import (
    aprobar_usuario,
    cerrar,
    entrar,
    estado_sesion,
    listar_roles,
    listar_solicitudes,
    rechazar_usuario,
    registrar,
)

router = APIRouter(prefix="/api/sesion", tags=["sesion"])


@router.get("")
def estado(request: Request, session: Session = Depends(sesion_clinica)):
    return estado_sesion(session, request)


@router.get("/roles")
def roles(session: Session = Depends(sesion_clinica)):
    return {"roles": listar_roles(session)}


@router.get("/usuarios/pendientes")
def pendientes(ctx: ContextoCentro = Depends(contexto_centro), session: Session = Depends(sesion_clinica)):
    return listar_solicitudes(session, ctx.usuario_id, ctx.centro_id)


@router.post("/usuarios/{usuario_id}/aprobar")
def aprobar(usuario_id: int, ctx: ContextoCentro = Depends(contexto_centro), session: Session = Depends(sesion_clinica)):
    return aprobar_usuario(session, ctx.usuario_id, ctx.centro_id, usuario_id)


@router.post("/usuarios/{usuario_id}/rechazar")
def rechazar(usuario_id: int, ctx: ContextoCentro = Depends(contexto_centro), session: Session = Depends(sesion_clinica)):
    return rechazar_usuario(session, ctx.usuario_id, ctx.centro_id, usuario_id)


@router.post("")
def iniciar(payload: dict, response: Response, session: Session = Depends(sesion_clinica)):
    return entrar(
        session,
        str(payload.get("cuenta") or "").strip(),
        str(payload.get("clave") or ""),
        response,
        str(payload.get("rol") or "").strip(),
    )


@router.post("/registro")
def crear(payload: dict, response: Response, session: Session = Depends(sesion_clinica)):
    return registrar(
        session,
        str(payload.get("cuenta") or ""),
        str(payload.get("clave") or ""),
        str(payload.get("nombre") or ""),
        response,
        str(payload.get("rol") or "").strip(),
    )


@router.delete("")
def salir(request: Request, response: Response, session: Session = Depends(sesion_clinica)):
    cerrar(session, request, response)
    return {"cerrada": True}
