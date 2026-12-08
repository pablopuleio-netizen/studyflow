import os
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import session_scope
from .models import Asignacion, ProtocoloCentro, Usuario
from .sesion_piloto import usuario_de_sesion, usuario_desde_cookie


@dataclass(frozen=True)
class ContextoCentro:
    """Única entrada de centro para los módulos clínicos."""

    usuario_id: int
    centro_id: int


def sesion_clinica():
    yield from session_scope()


def resolver_contexto(session: Session, usuario_id: int, centro_pedido: int | None) -> ContextoCentro:
    usuario = session.get(Usuario, usuario_id)
    estado = (getattr(usuario, "estado_cuenta", None) or "aprobado").strip().lower() if usuario else ""
    if usuario is None or not usuario.activo or estado != "aprobado":
        raise HTTPException(status_code=401, detail="usuario no autenticado")
    asignaciones = session.scalars(select(Asignacion).where(Asignacion.usuario_id == usuario.id, Asignacion.hasta.is_(None))).all()
    centros = set()
    for asignacion in asignaciones:
        if asignacion.centro_id is not None:
            centros.add(asignacion.centro_id)
        elif asignacion.protocolo_centro_id is not None:
            enlace = session.get(ProtocoloCentro, asignacion.protocolo_centro_id)
            if enlace is not None:
                centros.add(enlace.centro_id)
    if not centros:
        raise HTTPException(status_code=403, detail="el usuario no tiene un centro")
    if centro_pedido is not None:
        if centro_pedido not in centros:
            raise HTTPException(status_code=403, detail="el centro no pertenece al usuario")
        elegido = centro_pedido
    elif len(centros) == 1:
        elegido = next(iter(centros))
    else:
        raise HTTPException(status_code=403, detail="hay que indicar el centro")
    return ContextoCentro(usuario_id=usuario.id, centro_id=elegido)


def contexto_centro(request: Request, session: Session = Depends(sesion_clinica)) -> ContextoCentro:
    if os.getenv("STUDYFLOW_IDENTIDAD", "local") == "local":
        texto = request.headers.get("X-Usuario-Id")
        if not texto:
            raise HTTPException(status_code=401, detail="usuario no autenticado")
        centro = request.headers.get("X-Centro-Id")
        usuario_id, centro_pedido = int(texto), int(centro) if centro else None
    else:
        usuario_id, centro_pedido = usuario_de_sesion(session, request)
    return resolver_contexto(session, usuario_id, centro_pedido)


def contexto_extension(request: Request, session: Session = Depends(sesion_clinica)) -> ContextoCentro:
    """Puente extensión ↔ API: cookie de sesión si existe; si no, X-Usuario-Id.

    La extensión Chrome no envía la cookie httponly de StudyFlow (origen distinto).
    Sigue exigiendo usuario activo/aprobado y asignación de centro vía resolver_contexto.
    """
    centro = request.headers.get("X-Centro-Id")
    centro_pedido = int(centro) if centro else None
    if os.getenv("STUDYFLOW_IDENTIDAD", "local") == "local":
        texto = (request.headers.get("X-Usuario-Id") or "").strip()
        if not texto:
            raise HTTPException(status_code=401, detail="usuario no autenticado")
        return resolver_contexto(session, int(texto), centro_pedido)
    try:
        usuario_id = usuario_desde_cookie(session, request)
        return resolver_contexto(session, usuario_id, centro_pedido)
    except HTTPException:
        texto = (request.headers.get("X-Usuario-Id") or "").strip()
        if not texto:
            raise
        try:
            usuario_id = int(texto)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="X-Usuario-Id inválido") from exc
        return resolver_contexto(session, usuario_id, centro_pedido)


def contexto_escritura_calendar(request: Request, session: Session = Depends(sesion_clinica)) -> ContextoCentro:
    """Escritura Calendar: usuario_id solo desde cookie de sesión validada por el servidor.

    Si llega X-Usuario-Id distinto al de la sesión, se rechaza (anti-spoofing).
    """
    usuario_id = usuario_desde_cookie(session, request)
    encabezado = (request.headers.get("X-Usuario-Id") or "").strip()
    if encabezado:
        try:
            pretendido = int(encabezado)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="X-Usuario-Id inválido") from exc
        if pretendido != usuario_id:
            raise HTTPException(
                status_code=403,
                detail="la sesión autenticada no coincide con X-Usuario-Id; la escritura usa solo la sesión del servidor",
            )
    centro = request.headers.get("X-Centro-Id")
    centro_pedido = int(centro) if centro else None
    return resolver_contexto(session, usuario_id, centro_pedido)
