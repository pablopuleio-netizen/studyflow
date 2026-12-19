"""Sesión del piloto. No lee X-Usuario-Id. La clave solo se guarda como hash."""

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Asignacion, Centro, Rol, SesionAcceso, Usuario

COOKIE = "studyflow_sesion"
_HORAS = 12
_CUENTA = re.compile(r"^[A-Za-z0-9._@+-]{3,80}$")
PENDIENTE = "pendiente"
APROBADO = "aprobado"
RECHAZADO = "rechazado"


def hash_clave(clave: str, sal: str | None = None) -> str:
    sal = sal or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", clave.encode(), bytes.fromhex(sal), 120_000).hex()
    return f"{sal}${digest}"


def clave_valida(clave: str, guardada: str | None) -> bool:
    if not guardada or "$" not in guardada:
        return False
    sal, digest = guardada.split("$", 1)
    candidato = hash_clave(clave, sal).split("$", 1)[1]
    return hmac.compare_digest(candidato, digest)


def abrir(session: Session, usuario_id: int, response: Response, rol_codigo: str = "") -> None:
    token = secrets.token_urlsafe(32)
    session.add(SesionAcceso(
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        usuario_id=usuario_id,
        vence_en=datetime.now(timezone.utc) + timedelta(hours=_HORAS),
        rol_codigo=(rol_codigo or "").strip().casefold() or None,
    ))
    session.flush()
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=_HORAS * 3600, path="/")


def cerrar(session: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE) or ""
    fila = _fila(session, token)
    if fila is not None:
        session.delete(fila)
    response.delete_cookie(COOKIE, path="/")


def _sesion_vigente(session: Session, request: Request) -> SesionAcceso:
    token = request.cookies.get(COOKIE) or ""
    fila = _fila(session, token)
    if fila is None:
        raise HTTPException(status_code=401, detail="sesión no iniciada")
    vence = fila.vence_en if fila.vence_en.tzinfo else fila.vence_en.replace(tzinfo=timezone.utc)
    if vence < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="sesión no iniciada")
    return fila


def usuario_desde_cookie(session: Session, request: Request) -> int:
    """Usuario de la cookie httponly validada en servidor. No lee X-Usuario-Id."""
    return _sesion_vigente(session, request).usuario_id


def usuario_de_sesion(session: Session, request: Request) -> tuple[int, None]:
    if os.getenv("STUDYFLOW_IDENTIDAD", "local") == "local":
        raise HTTPException(status_code=503, detail="el piloto no está activo")
    return usuario_desde_cookie(session, request), None


def roles_activos_sesion(session: Session, request: Request) -> list[str]:
    """Rol elegido al ingresar; si la sesión es vieja, todos los roles del usuario."""
    fila = _sesion_vigente(session, request)
    todos = _roles_usuario(session, fila.usuario_id)
    activo = (fila.rol_codigo or "").strip().casefold()
    if activo and activo in todos:
        return [activo]
    return sorted(todos)


def estado_sesion(session: Session, request: Request) -> dict:
    """Indica si hay cookie válida. Nunca incluye la clave ni el hash."""
    if os.getenv("STUDYFLOW_IDENTIDAD", "local") == "local":
        return {"autenticado": False, "modo": "local"}
    try:
        fila = _sesion_vigente(session, request)
    except HTTPException:
        return {"autenticado": False, "modo": "sesion"}
    usuario = session.get(Usuario, fila.usuario_id)
    if usuario is None or not _cuenta_habilitada(usuario):
        return {"autenticado": False, "modo": "sesion"}
    roles = roles_activos_sesion(session, request)
    correo_ok = bool(usuario.correo_institucional_confirmado and (usuario.correo_institucional or "").strip())
    google_conectado = False
    if correo_ok:
        from ..cuenta_google.oauth import estado_vinculo

        google_conectado = bool(
            estado_vinculo(
                usuario.id,
                correo_institucional=usuario.correo_institucional or "",
                correo_confirmado=True,
                cuenta_google_db=usuario.cuenta_google_calendar or "",
            ).get("conectado")
        )
    return {
        "autenticado": True,
        "modo": "sesion",
        "usuario_id": usuario.id,
        "nombre": usuario.nombre_para_mostrar,
        "roles": roles,
        "rol_activo": roles[0] if len(roles) == 1 else (fila.rol_codigo or ""),
        "es_administrador": "administrador" in roles,
        "correo_institucional_confirmado": correo_ok,
        "google_conectado": google_conectado,
        "requiere_mi_cuenta_google": not google_conectado,
    }


_ROLES_ACCESO = {
    "investigador",
    "subinvestigador",
    "coordinador",
    "farmaceutico",
    "laboratorio",
    "recepcion",
    "administrador",
}


def listar_roles(session: Session) -> list[dict]:
    """Roles del desplegable de ingreso. Sin monitor ni data manager."""
    return [
        {"codigo": fila.codigo, "nombre": fila.nombre}
        for fila in session.scalars(select(Rol).order_by(Rol.id)).all()
        if fila.codigo in _ROLES_ACCESO
    ]


def entrar(session: Session, cuenta: str, clave: str, response: Response, rol: str = "") -> dict:
    usuario = session.scalar(select(Usuario).where(Usuario.cuenta == cuenta))
    if usuario is None or not clave_valida(clave, usuario.clave_hash):
        raise HTTPException(status_code=401, detail="cuenta o clave incorrecta")
    estado = (usuario.estado_cuenta or APROBADO).strip().lower()
    if estado == PENDIENTE:
        raise HTTPException(status_code=403, detail="tu cuenta está pendiente de aprobación del administrador")
    if estado == RECHAZADO:
        raise HTTPException(status_code=403, detail="tu solicitud de cuenta fue rechazada")
    if not usuario.activo or estado != APROBADO:
        raise HTTPException(status_code=401, detail="cuenta o clave incorrecta")
    elegido = _rol_pedido(session, rol)
    if not _usuario_tiene_rol(session, usuario.id, elegido.id):
        raise HTTPException(status_code=403, detail="esa cuenta no tiene el rol elegido")
    abrir(session, usuario.id, response, rol_codigo=elegido.codigo)
    return {"usuario_id": usuario.id, "nombre": usuario.nombre_para_mostrar, "rol": elegido.codigo}


def recuperar_clave(session: Session, cuenta: str, clave: str) -> dict:
    """Reemplaza la clave de una cuenta ya activa. No abre sesión ni aprueba pendientes."""
    cuenta = (cuenta or "").strip()
    if not _CUENTA.match(cuenta):
        raise HTTPException(status_code=400, detail="la cuenta debe tener entre 3 y 80 caracteres válidos")
    if len(clave or "") < 8:
        raise HTTPException(status_code=400, detail="la clave debe tener al menos 8 caracteres")
    usuario = session.scalar(select(Usuario).where(Usuario.cuenta == cuenta))
    if usuario is None:
        raise HTTPException(status_code=404, detail="no hay una cuenta con ese nombre")
    estado = (usuario.estado_cuenta or APROBADO).strip().lower()
    if estado == PENDIENTE:
        raise HTTPException(status_code=403, detail="tu cuenta está pendiente de aprobación del administrador")
    if estado == RECHAZADO or not usuario.activo or estado != APROBADO:
        raise HTTPException(status_code=403, detail="esa cuenta no está activa")
    usuario.clave_hash = hash_clave(clave)
    for fila in session.scalars(select(SesionAcceso).where(SesionAcceso.usuario_id == usuario.id)).all():
        session.delete(fila)
    session.flush()
    return {"ok": True, "mensaje": "La clave quedó actualizada. Ingresá con la nueva."}


def registrar(session: Session, cuenta: str, clave: str, nombre: str, response: Response, rol: str = "") -> dict:
    """Crea la solicitud de cuenta. Queda pendiente hasta que un administrador la apruebe."""
    del response  # no abre sesión
    cuenta = (cuenta or "").strip()
    nombre = (nombre or "").strip()
    if not _CUENTA.match(cuenta):
        raise HTTPException(status_code=400, detail="la cuenta debe tener entre 3 y 80 caracteres válidos")
    if len(clave or "") < 8:
        raise HTTPException(status_code=400, detail="la clave debe tener al menos 8 caracteres")
    if len(nombre) < 2 or len(nombre) > 200:
        raise HTTPException(status_code=400, detail="indicá el nombre para mostrar")
    if session.scalar(select(Usuario).where(Usuario.cuenta == cuenta)) is not None:
        raise HTTPException(status_code=409, detail="esa cuenta ya existe")
    centro = _centro_registro(session)
    elegido = _rol_pedido(session, rol)
    ahora = datetime.now(timezone.utc)
    usuario = Usuario(
        nombre_para_mostrar=nombre,
        cuenta=cuenta,
        clave_hash=hash_clave(clave),
        activo=False,
        estado_cuenta=PENDIENTE,
        creado_en=ahora,
    )
    session.add(usuario)
    session.flush()
    session.add(Asignacion(usuario_id=usuario.id, rol_id=elegido.id, centro_id=centro.id, desde=ahora, creado_en=ahora))
    session.flush()
    return {
        "usuario_id": usuario.id,
        "nombre": usuario.nombre_para_mostrar,
        "rol": elegido.codigo,
        "pendiente": True,
        "estado_cuenta": PENDIENTE,
    }


def listar_solicitudes(session: Session, actor_id: int, centro_id: int) -> dict:
    _exigir_administrador(session, actor_id, centro_id)
    filas = session.execute(
        select(Usuario, Rol.codigo, Rol.nombre)
        .join(Asignacion, Asignacion.usuario_id == Usuario.id)
        .join(Rol, Rol.id == Asignacion.rol_id)
        .where(
            Usuario.estado_cuenta == PENDIENTE,
            Usuario.cuenta.is_not(None),
            Asignacion.hasta.is_(None),
        )
        .order_by(Usuario.creado_en.desc())
    ).all()
    vistos: set[int] = set()
    solicitudes = []
    for usuario, rol_codigo, rol_nombre in filas:
        if usuario.id in vistos:
            continue
        vistos.add(usuario.id)
        solicitudes.append({
            "usuario_id": usuario.id,
            "cuenta": usuario.cuenta,
            "nombre": usuario.nombre_para_mostrar,
            "rol": rol_codigo,
            "rol_nombre": rol_nombre,
            "creado_en": usuario.creado_en.isoformat() if usuario.creado_en else None,
            "estado_cuenta": usuario.estado_cuenta,
        })
    return {"solicitudes": solicitudes}


def aprobar_usuario(session: Session, actor_id: int, centro_id: int, usuario_id: int) -> dict:
    _exigir_administrador(session, actor_id, centro_id)
    usuario = session.get(Usuario, usuario_id)
    if usuario is None or not usuario.cuenta:
        raise HTTPException(status_code=404, detail="solicitud no encontrada")
    if (usuario.estado_cuenta or "").strip().lower() != PENDIENTE:
        raise HTTPException(status_code=409, detail="esa solicitud ya fue resuelta")
    usuario.estado_cuenta = APROBADO
    usuario.activo = True
    session.flush()
    return {"usuario_id": usuario.id, "estado_cuenta": APROBADO, "activo": True}


def rechazar_usuario(session: Session, actor_id: int, centro_id: int, usuario_id: int) -> dict:
    _exigir_administrador(session, actor_id, centro_id)
    usuario = session.get(Usuario, usuario_id)
    if usuario is None or not usuario.cuenta:
        raise HTTPException(status_code=404, detail="solicitud no encontrada")
    if (usuario.estado_cuenta or "").strip().lower() != PENDIENTE:
        raise HTTPException(status_code=409, detail="esa solicitud ya fue resuelta")
    ahora = datetime.now(timezone.utc)
    usuario.estado_cuenta = RECHAZADO
    usuario.activo = False
    for asignacion in session.scalars(
        select(Asignacion).where(Asignacion.usuario_id == usuario.id, Asignacion.hasta.is_(None))
    ).all():
        asignacion.hasta = ahora
    session.flush()
    return {"usuario_id": usuario.id, "estado_cuenta": RECHAZADO, "activo": False}


_CORREO = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def listar_sc_correo(session: Session, actor_id: int, centro_id: int) -> dict:
    """Usuarios activos y aprobados del centro (admin confirma correo institucional)."""
    return listar_usuarios_correo(session, actor_id, centro_id)


def listar_usuarios_correo(session: Session, actor_id: int, centro_id: int) -> dict:
    """Cuentas activas/aprobadas del centro para confirmar correo institucional (todos los roles)."""
    _exigir_administrador(session, actor_id, centro_id)
    filas = session.execute(
        select(Usuario, Rol.codigo, Rol.nombre)
        .join(Asignacion, Asignacion.usuario_id == Usuario.id)
        .join(Rol, Rol.id == Asignacion.rol_id)
        .where(
            Asignacion.centro_id == centro_id,
            Asignacion.hasta.is_(None),
            Rol.codigo.in_(sorted(_ROLES_ACCESO)),
            Usuario.activo.is_(True),
            Usuario.estado_cuenta == APROBADO,
            Usuario.cuenta.is_not(None),
        )
        .order_by(Usuario.nombre_para_mostrar)
    ).all()
    vistos: set[int] = set()
    usuarios = []
    for usuario, rol_codigo, rol_nombre in filas:
        if usuario.id in vistos:
            continue
        vistos.add(usuario.id)
        usuarios.append({
            "usuario_id": usuario.id,
            "cuenta": usuario.cuenta,
            "nombre": usuario.nombre_para_mostrar,
            "rol": rol_codigo,
            "rol_nombre": rol_nombre,
            "correo_institucional": usuario.correo_institucional or "",
            "correo_institucional_confirmado": bool(usuario.correo_institucional_confirmado),
            "cuenta_google_calendar": usuario.cuenta_google_calendar or "",
            "estado_cuenta": usuario.estado_cuenta,
        })
    return {"usuarios": usuarios}


def confirmar_correo_institucional(
    session: Session,
    actor_id: int,
    centro_id: int,
    usuario_id: int,
    correo: str,
) -> dict:
    """El administrador confirma el correo institucional (requisito para vincular Google)."""
    _exigir_administrador(session, actor_id, centro_id)
    correo = (correo or "").strip()
    if not _CORREO.match(correo):
        raise HTTPException(status_code=400, detail="indicá un correo institucional válido")
    usuario = session.get(Usuario, usuario_id)
    if usuario is None or not usuario.cuenta:
        raise HTTPException(status_code=404, detail="usuario no encontrado")
    if not usuario.activo or (usuario.estado_cuenta or "").strip().lower() != APROBADO:
        raise HTTPException(status_code=409, detail="solo se confirma correo de cuentas activas y aprobadas")
    roles = _roles_usuario(session, usuario.id)
    if not (roles & _ROLES_ACCESO):
        raise HTTPException(status_code=403, detail="ese usuario no tiene un rol de acceso al piloto")
    pertenece = session.scalar(
        select(Asignacion.id).where(
            Asignacion.usuario_id == usuario.id,
            Asignacion.centro_id == centro_id,
            Asignacion.hasta.is_(None),
        )
    )
    if pertenece is None:
        raise HTTPException(status_code=403, detail="el usuario no pertenece a este centro")
    usuario.correo_institucional = correo
    usuario.correo_institucional_confirmado = True
    session.flush()
    return {
        "usuario_id": usuario.id,
        "correo_institucional": usuario.correo_institucional,
        "correo_institucional_confirmado": True,
    }


def _cuenta_habilitada(usuario: Usuario) -> bool:
    return bool(usuario.activo) and (usuario.estado_cuenta or APROBADO).strip().lower() == APROBADO


def _roles_usuario(session: Session, usuario_id: int) -> set[str]:
    return set(
        session.scalars(
            select(Rol.codigo)
            .join(Asignacion, Asignacion.rol_id == Rol.id)
            .where(Asignacion.usuario_id == usuario_id, Asignacion.hasta.is_(None))
        )
    )


def _exigir_administrador(session: Session, actor_id: int, centro_id: int) -> None:
    from .auditoria import roles_de

    if "administrador" not in roles_de(session, centro_id, actor_id):
        raise HTTPException(status_code=403, detail="solo el administrador puede gestionar solicitudes")


def _centro_registro(session: Session) -> Centro:
    codigo = (os.getenv("STUDYFLOW_CENTRO_REGISTRO") or "82687").strip()
    centro = session.scalar(select(Centro).where(Centro.codigo == codigo))
    if centro is None:
        centro = session.scalar(select(Centro).order_by(Centro.id))
    if centro is None:
        raise HTTPException(status_code=503, detail="no hay un centro para registrar usuarios")
    return centro


def _rol_pedido(session: Session, codigo: str) -> Rol:
    pedido = (codigo or "").strip()
    if not pedido:
        raise HTTPException(status_code=400, detail="elegí un rol")
    if pedido not in _ROLES_ACCESO:
        raise HTTPException(status_code=400, detail="ese rol no está disponible")
    rol = session.scalar(select(Rol).where(Rol.codigo == pedido))
    if rol is None:
        raise HTTPException(status_code=400, detail="ese rol no existe")
    return rol


def _usuario_tiene_rol(session: Session, usuario_id: int, rol_id: int) -> bool:
    return session.scalar(
        select(Asignacion.id).where(
            Asignacion.usuario_id == usuario_id,
            Asignacion.rol_id == rol_id,
            Asignacion.hasta.is_(None),
        )
    ) is not None


def _fila(session: Session, token: str) -> SesionAcceso | None:
    if not token:
        return None
    digest = hashlib.sha256(token.encode()).hexdigest()
    return session.scalar(select(SesionAcceso).where(SesionAcceso.token_hash == digest))
