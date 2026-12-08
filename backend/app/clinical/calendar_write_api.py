"""Agendar / Reprogramar / Conectar Calendar: solo SC CEMEDIC con sesión y correo confirmado."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from ..calendar.agenda_write import agendar_cita, reprogramar_cita
from ..calendar.oauth_write import (
    CUENTA_DISTINTA,
    OAUTH_NO_CONFIGURADO,
    CalendarOAuthError,
    completar_autorizacion,
    desconectar,
    enlace_consentimiento,
    estado_conexion,
)
from ..calendar.write_client import (
    SIN_ESCRITURA_CONECTADA,
    SIN_PERMISO_EDICION,
    CalendarWriteDenied,
    default_write_client,
)
from .auditoria import roles_de
from .contexto import ContextoCentro, contexto_escritura_calendar, sesion_clinica
from .database import fijar_centro
from .models import Centro, Usuario
from .sesion_piloto import usuario_desde_cookie

router = APIRouter(prefix="/api/clinical/calendar", tags=["calendar-write"])

ROLES_SC = {"coordinador"}
CENTRO_CEMEDIC = "82687"
CORREO_NO_CONFIRMADO = (
    "El administrador debe confirmar tu correo institucional antes de conectar Google Calendar."
)


def _centro_cemedic(session: Session, centro_id: int) -> Centro:
    centro = session.get(Centro, centro_id)
    if centro is None or (centro.codigo or "").strip() != CENTRO_CEMEDIC:
        raise HTTPException(status_code=403, detail="solo Study Coordinators de CEMEDIC pueden usar Calendar de escritura")
    return centro


def _es_sc_activo_aprobado(session: Session, centro_id: int, usuario: Usuario | None) -> bool:
    if usuario is None or not usuario.activo:
        return False
    estado = (usuario.estado_cuenta or "").strip().casefold()
    if estado != "aprobado":
        return False
    try:
        _centro_cemedic(session, centro_id)
    except HTTPException:
        return False
    return "coordinador" in roles_de(session, centro_id, usuario.id)


def _exigir_sc_cemedic(session: Session, ctx: ContextoCentro, *, exigir_correo: bool = True) -> Usuario:
    """Sesión servidor + SC activo aprobado CEMEDIC. La escritura exige correo institucional confirmado."""
    fijar_centro(session, ctx.centro_id)
    usuario = session.get(Usuario, ctx.usuario_id)
    if not _es_sc_activo_aprobado(session, ctx.centro_id, usuario):
        estado = (getattr(usuario, "estado_cuenta", None) or "").strip().casefold() if usuario else ""
        if usuario is None or not usuario.activo or estado != "aprobado":
            raise HTTPException(status_code=401, detail="identidad no verificada")
        _centro_cemedic(session, ctx.centro_id)
        raise HTTPException(
            status_code=403,
            detail="solo un Study Coordinator verificado puede agendar o reprogramar",
        )
    assert usuario is not None
    if exigir_correo and not bool(usuario.correo_institucional_confirmado and (usuario.correo_institucional or "").strip()):
        raise HTTPException(status_code=403, detail=CORREO_NO_CONFIRMADO)
    return usuario


def _http_escritura(exc: Exception) -> HTTPException:
    if isinstance(exc, CalendarWriteDenied):
        detalle = str(exc) or SIN_PERMISO_EDICION
        codigo = 403 if SIN_PERMISO_EDICION in detalle or "lectura" in detalle.casefold() else 503
        if SIN_ESCRITURA_CONECTADA in detalle or "todavía no autorizó" in detalle:
            codigo = 503
        return HTTPException(status_code=codigo, detail=detalle)
    if isinstance(exc, ValueError):
        return HTTPException(status_code=422, detail=str(exc))
    return HTTPException(status_code=500, detail="no se pudo guardar en Calendar")


def _html_resultado(titulo: str, cuerpo: str, ok: bool = True) -> HTMLResponse:
    color = "#0f5132" if ok else "#842029"
    fondo = "#d1e7dd" if ok else "#f8d7da"
    return HTMLResponse(
        f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{titulo}</title></head>
<body style="font-family:Segoe UI,sans-serif;max-width:40rem;margin:3rem auto;padding:1.5rem;background:{fondo};color:{color};border-radius:12px">
<h1 style="margin-top:0">{titulo}</h1>
<p>{cuerpo}</p>
<p>Podés cerrar esta pestaña y volver a StudyFlow → Mi cuenta.</p>
<script>try{{window.opener&&window.opener.postMessage({{type:'studyflow-google-oauth',ok:{str(ok).lower()}}},'*')}}catch(e){{}}</script>
</body></html>""",
        status_code=200 if ok else 400,
    )


@router.get("/escritura")
def estado_escritura(
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    """Estado de escritura Calendar del SC. La cuenta Google se vincula en Mi cuenta."""
    fijar_centro(session, ctx.centro_id)
    usuario = session.get(Usuario, ctx.usuario_id)
    if not _es_sc_activo_aprobado(session, ctx.centro_id, usuario):
        return {
            "visible": False,
            "estado": "sin_conectar",
            "conectado": False,
            "puede_agendar": False,
            "motivo": "Agendar y Reprogramar son solo para Study Coordinators de CEMEDIC",
            "drive_readonly": True,
            "screening_readonly": True,
        }
    assert usuario is not None
    correo_ok = bool(usuario.correo_institucional_confirmado and (usuario.correo_institucional or "").strip())
    if not correo_ok:
        return {
            "visible": True,
            "estado": "sin_conectar",
            "conectado": False,
            "puede_agendar": False,
            "correo_confirmado": False,
            "motivo": CORREO_NO_CONFIRMADO,
            "mensaje": CORREO_NO_CONFIRMADO,
            "drive_readonly": True,
            "screening_readonly": True,
        }
    from ..cuenta_google.oauth import estado_vinculo

    cuenta = estado_vinculo(
        usuario.id,
        correo_institucional=usuario.correo_institucional or "",
        correo_confirmado=True,
        cuenta_google_db=usuario.cuenta_google_calendar or "",
    )
    conexion = estado_conexion(
        usuario.id,
        correo_institucional=usuario.correo_institucional or "",
        correo_confirmado=True,
        cuenta_google_db=usuario.cuenta_google_calendar or "",
    )
    escritura_ok = conexion.get("estado") == "conectado"
    if not cuenta.get("conectado"):
        mensaje = "Conectá tu cuenta Google en Mi cuenta. Después habilitá Agendar y Reprogramar."
    elif not escritura_ok:
        mensaje = (
            conexion.get("mensaje")
            or "Tu cuenta Google está vinculada. Habilitá Agendar y Reprogramar en Mi cuenta para escribir en Calendar."
        )
    else:
        mensaje = None
    return {
        "visible": True,
        "usuario_id": usuario.id,
        "token_por_usuario": True,
        "sesion_servidor": True,
        "cuenta_google_vinculada": bool(cuenta.get("conectado")),
        "puede_conectar": True,
        "puede_habilitar_escritura": bool(cuenta.get("conectado")),
        "puede_desconectar": conexion["token_en_servidor"],
        "puede_agendar": escritura_ok,
        "drive_readonly": True,
        "screening_readonly": True,
        "aviso_solo_lectura": (
            "Si tu cuenta Google solo tiene lectura en ese calendario, al agendar vas a recibir un aviso."
        ),
        **conexion,
        "mensaje": mensaje,
        "cuenta_google": cuenta.get("cuenta_google") or conexion.get("cuenta_google") or "",
    }


@router.post("/conectar")
def conectar_calendar(
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    """Habilita escritura Calendar (calendar.events) para el SC. Requiere cuenta Google ya vinculada."""
    usuario = _exigir_sc_cemedic(session, ctx, exigir_correo=True)
    from ..cuenta_google.oauth import estado_vinculo

    cuenta = estado_vinculo(
        usuario.id,
        correo_institucional=usuario.correo_institucional or "",
        correo_confirmado=True,
        cuenta_google_db=usuario.cuenta_google_calendar or "",
    )
    if not cuenta.get("conectado"):
        raise HTTPException(status_code=409, detail="primero conectá tu cuenta Google desde Mi cuenta")
    try:
        url = enlace_consentimiento(
            usuario.id,
            correo_institucional=usuario.correo_institucional or "",
        )
    except CalendarOAuthError as exc:
        raise HTTPException(status_code=503, detail=str(exc) or OAUTH_NO_CONFIGURADO) from exc
    correo = (usuario.correo_institucional or "").strip()
    return {
        "url": url,
        "usuario_id": usuario.id,
        "correo_institucional": usuario.correo_institucional,
        "mensaje": (
            f"Se abre Google para Agendar/Reprogramar con {correo}. "
            "Si muestra la cuenta personal, cambiá a la institucional antes de Continuar."
        ),
    }


@router.get("/callback", response_class=HTMLResponse)
def callback_calendar(
    request: Request,
    session: Session = Depends(sesion_clinica),
    code: str = "",
    state: str = "",
    error: str = "",
):
    if error:
        return _html_resultado("Google no autorizó Calendar", f"Google respondió: {error}.", ok=False)
    if not code or not state:
        return _html_resultado("Falta la respuesta de Google", "No llegó el código de autorización.", ok=False)

    usuario_sesion_id: int | None = None
    try:
        usuario_sesion_id = usuario_desde_cookie(session, request)
    except HTTPException:
        usuario_sesion_id = None

    # Leemos el pendiente sin consumirlo todavía vía completar_autorizacion;
    # necesitamos el correo institucional del SC dueño del flujo.
    from ..calendar.oauth_write import OAUTH_PENDING_DIR

    pendiente_path = OAUTH_PENDING_DIR / f"{state}.json"
    if not pendiente_path.is_file():
        return _html_resultado("Autorización inválida", "No hay una autorización de Calendar en curso o ya se usó.", ok=False)
    import json

    try:
        pendiente = json.loads(pendiente_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _html_resultado("Autorización inválida", "El estado OAuth está corrupto.", ok=False)
    usuario_id = int(pendiente.get("usuario_id") or 0)
    usuario = session.get(Usuario, usuario_id) if usuario_id else None
    if usuario is None or not bool(usuario.correo_institucional_confirmado and (usuario.correo_institucional or "").strip()):
        return _html_resultado(
            "No se pudo completar",
            "El Study Coordinator no tiene correo institucional confirmado.",
            ok=False,
        )
    if not _sc_sigue_habilitado(session, usuario):
        return _html_resultado(
            "Sin permiso de Study Coordinator",
            "Tu cuenta ya no es un Study Coordinator activo y aprobado de CEMEDIC. No se guardó la autorización.",
            ok=False,
        )

    try:
        resultado = completar_autorizacion(
            code=code,
            state=state,
            usuario_sesion_id=usuario_sesion_id,
            correo_institucional=usuario.correo_institucional or "",
        )
    except CalendarOAuthError as exc:
        return _html_resultado("No se pudo autorizar Calendar", str(exc), ok=False)
    except Exception as exc:
        return _html_resultado("No se pudo autorizar Calendar", str(exc), ok=False)

    if not resultado.get("ok"):
        return _html_resultado("Cuenta Google distinta", resultado.get("mensaje") or CUENTA_DISTINTA, ok=False)

    usuario.cuenta_google_calendar = str(resultado.get("cuenta_google") or "")
    session.commit()
    return _html_resultado(
        "Calendar conectado",
        f"Quedó vinculada {resultado.get('cuenta_google')} a tu usuario StudyFlow. Drive y Screening siguen en solo lectura.",
        ok=True,
    )


def _centro_id_sc(session: Session, usuario_id: int) -> int | None:
    from sqlalchemy import select

    from .models import Asignacion, Rol

    return session.scalar(
        select(Asignacion.centro_id)
        .join(Rol, Rol.id == Asignacion.rol_id)
        .join(Centro, Centro.id == Asignacion.centro_id)
        .where(
            Asignacion.usuario_id == usuario_id,
            Asignacion.hasta.is_(None),
            Rol.codigo == "coordinador",
            Centro.codigo == CENTRO_CEMEDIC,
        )
        .limit(1)
    )


def _sc_sigue_habilitado(session: Session, usuario: Usuario) -> bool:
    centro_id = _centro_id_sc(session, usuario.id)
    if centro_id is None:
        return False
    return _es_sc_activo_aprobado(session, centro_id, usuario)


@router.post("/desconectar")
def desconectar_calendar(
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    """Quita solo el token de escritura Calendar. El vínculo de Mi cuenta se gestiona aparte."""
    usuario = _exigir_sc_cemedic(session, ctx, exigir_correo=True)
    resultado = desconectar(usuario.id)
    session.commit()
    return {
        **resultado,
        "estado": "sin_conectar",
        "mensaje": "Se deshabilitó Agendar/Reprogramar. Tu cuenta Google en Mi cuenta sigue vinculada.",
        "drive_readonly": True,
        "screening_readonly": True,
    }


@router.get("/permiso")
def permiso_calendario(
    calendar_id: str,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    usuario = _exigir_sc_cemedic(session, ctx, exigir_correo=True)
    writer = default_write_client(usuario.id)
    if not writer.connected():
        raise HTTPException(status_code=503, detail=SIN_ESCRITURA_CONECTADA)
    try:
        rol = writer.access_role(calendar_id)
        puede = rol in {"owner", "writer"}
    except Exception as exc:
        raise _http_escritura(exc) from exc
    return {
        "calendar_id": calendar_id,
        "usuario_id": usuario.id,
        "cuenta_google": usuario.cuenta_google_calendar or "",
        "access_role": rol,
        "puede_editar": puede,
        "mensaje": None if puede else SIN_PERMISO_EDICION,
    }


@router.post("/agendar")
def agendar(
    payload: dict,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    """Crea un evento con la cuenta Google del SC de la sesión. Drive y Screening no se modifican."""
    usuario = _exigir_sc_cemedic(session, ctx, exigir_correo=True)
    try:
        dia = date.fromisoformat(str(payload.get("fecha") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="fecha inválida") from exc
    try:
        resultado = agendar_cita(
            protocolo=str(payload.get("protocolo") or ""),
            participante_id=str(payload.get("participante_id") or ""),
            nombre=str(payload.get("nombre") or ""),
            visita=str(payload.get("visita") or ""),
            medico=str(payload.get("medico") or ""),
            day=dia,
            hora_inicio=str(payload.get("hora_inicio") or ""),
            hora_fin=(str(payload["hora_fin"]) if payload.get("hora_fin") else None),
            description=str(payload.get("description") or payload.get("descripcion") or ""),
            calendar_id=(str(payload["calendar_id"]) if payload.get("calendar_id") else None),
            usuario_id=usuario.id,
        )
    except Exception as exc:
        raise _http_escritura(exc) from exc
    return resultado


@router.post("/reprogramar")
def reprogramar(
    payload: dict,
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    """Actualiza el mismo evento con la cuenta Google del SC de la sesión."""
    usuario = _exigir_sc_cemedic(session, ctx, exigir_correo=True)
    try:
        dia = date.fromisoformat(str(payload.get("fecha") or ""))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="fecha inválida") from exc
    try:
        resultado = reprogramar_cita(
            cita_id=str(payload.get("cita_id") or ""),
            day=dia,
            hora_inicio=str(payload.get("hora_inicio") or ""),
            hora_fin=(str(payload["hora_fin"]) if payload.get("hora_fin") else None),
            summary=(str(payload["summary"]) if payload.get("summary") is not None else None),
            description=(str(payload["description"]) if payload.get("description") is not None else None),
            usuario_id=usuario.id,
        )
    except Exception as exc:
        raise _http_escritura(exc) from exc
    return resultado
