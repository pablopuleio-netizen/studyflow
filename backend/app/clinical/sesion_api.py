from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from .contexto import contexto_centro, sesion_clinica, ContextoCentro
from .sesion_piloto import (
    aprobar_usuario,
    cerrar,
    confirmar_correo_institucional,
    entrar,
    estado_sesion,
    listar_roles,
    listar_sc_correo,
    listar_solicitudes,
    listar_usuarios_correo,
    rechazar_usuario,
    recuperar_clave,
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


@router.get("/usuarios/sc")
def sc_correo(ctx: ContextoCentro = Depends(contexto_centro), session: Session = Depends(sesion_clinica)):
    """Compat: lista usuarios aprobados del centro (no solo SC)."""
    return listar_sc_correo(session, ctx.usuario_id, ctx.centro_id)


@router.get("/usuarios/aprobados")
def usuarios_aprobados(ctx: ContextoCentro = Depends(contexto_centro), session: Session = Depends(sesion_clinica)):
    return listar_usuarios_correo(session, ctx.usuario_id, ctx.centro_id)


@router.post("/usuarios/{usuario_id}/correo-institucional")
def correo_institucional(
    usuario_id: int,
    payload: dict,
    ctx: ContextoCentro = Depends(contexto_centro),
    session: Session = Depends(sesion_clinica),
):
    return confirmar_correo_institucional(
        session,
        ctx.usuario_id,
        ctx.centro_id,
        usuario_id,
        str(payload.get("correo") or payload.get("correo_institucional") or ""),
    )


@router.post("")
def iniciar(payload: dict, response: Response, session: Session = Depends(sesion_clinica)):
    return entrar(
        session,
        str(payload.get("cuenta") or "").strip(),
        str(payload.get("clave") or ""),
        response,
        str(payload.get("rol") or "").strip(),
    )


@router.post("/recuperar")
def recuperar(payload: dict, session: Session = Depends(sesion_clinica)):
    return recuperar_clave(
        session,
        str(payload.get("cuenta") or ""),
        str(payload.get("clave") or ""),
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
