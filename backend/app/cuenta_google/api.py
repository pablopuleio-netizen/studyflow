"""API Mi cuenta · Conectar cuenta Google (todos los roles aprobados)."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from ..calendar.oauth_write import (
    CalendarOAuthError,
    desconectar as desconectar_escritura,
    enlace_consentimiento as enlace_escritura,
    estado_conexion as estado_escritura_calendar,
)
from ..calendar.write_client import WRITE_SCOPE, default_write_client
from ..clinical.auditoria import roles_de
from ..clinical.contexto import ContextoCentro, contexto_escritura_calendar, sesion_clinica
from ..clinical.database import fijar_centro
from ..clinical.models import Usuario
from ..clinical.sesion_piloto import usuario_desde_cookie
from .oauth import (
    CUENTA_DISTINTA,
    OAUTH_NO_CONFIGURADO,
    OAUTH_PENDING_DIR,
    CuentaGoogleError,
    completar_autorizacion,
    desconectar_cuenta,
    enlace_consentimiento,
    estado_vinculo,
    scopes_lectura_para_roles,
)

router = APIRouter(prefix="/api/cuenta/google", tags=["cuenta-google"])

CORREO_NO_CONFIRMADO = (
    "El administrador debe confirmar tu correo institucional antes de conectar la cuenta Google."
)


def _exigir_aprobado(session: Session, ctx: ContextoCentro) -> Usuario:
    fijar_centro(session, ctx.centro_id)
    usuario = session.get(Usuario, ctx.usuario_id)
    estado = (getattr(usuario, "estado_cuenta", None) or "").strip().casefold() if usuario else ""
    if usuario is None or not usuario.activo or estado != "aprobado":
        raise HTTPException(status_code=401, detail="identidad no verificada")
    return usuario


def _html(titulo: str, cuerpo: str, ok: bool = True) -> HTMLResponse:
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


@router.get("")
def estado(
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    usuario = _exigir_aprobado(session, ctx)
    roles = roles_de(session, ctx.centro_id, usuario.id)
    correo_ok = bool(usuario.correo_institucional_confirmado and (usuario.correo_institucional or "").strip())
    vinculo = estado_vinculo(
        usuario.id,
        correo_institucional=usuario.correo_institucional or "",
        correo_confirmado=correo_ok,
        cuenta_google_db=usuario.cuenta_google_calendar or "",
    )
    es_sc = "coordinador" in roles
    escritura = None
    if es_sc and correo_ok:
        escritura = estado_escritura_calendar(
            usuario.id,
            correo_institucional=usuario.correo_institucional or "",
            correo_confirmado=True,
            cuenta_google_db=usuario.cuenta_google_calendar or "",
        )
        writer = default_write_client(usuario.id)
        escritura = {
            **escritura,
            "habilitada": writer.connected() and escritura.get("estado") == "conectado",
            "scope_escritura": WRITE_SCOPE,
        }
    return {
        "usuario_id": usuario.id,
        "nombre": usuario.nombre_para_mostrar,
        "roles": sorted(roles),
        "es_sc": es_sc,
        "correo_confirmado": correo_ok,
        "puede_conectar": correo_ok,
        "scopes_lectura": scopes_lectura_para_roles(roles),
        "drive_readonly": True,
        "screening_readonly": True,
        "agenda_central_separada": True,
        **vinculo,
        "escritura_calendar": escritura,
        "mensaje_bloqueo": None if correo_ok else CORREO_NO_CONFIRMADO,
    }


@router.post("/conectar")
def conectar(
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    usuario = _exigir_aprobado(session, ctx)
    if not bool(usuario.correo_institucional_confirmado and (usuario.correo_institucional or "").strip()):
        raise HTTPException(status_code=403, detail=CORREO_NO_CONFIRMADO)
    roles = roles_de(session, ctx.centro_id, usuario.id)
    try:
        url = enlace_consentimiento(
            usuario.id,
            roles,
            correo_institucional=usuario.correo_institucional or "",
        )
    except CuentaGoogleError as exc:
        raise HTTPException(status_code=503, detail=str(exc) or OAUTH_NO_CONFIGURADO) from exc
    correo = (usuario.correo_institucional or "").strip()
    return {
        "url": url,
        "usuario_id": usuario.id,
        "correo_institucional": usuario.correo_institucional,
        "scopes": scopes_lectura_para_roles(roles),
        "mensaje": (
            f"Se abre Google con {correo}. Si aparece otra cuenta (por ejemplo Gmail personal), "
            "cambiá a la institucional confirmada antes de Continuar."
        ),
    }


@router.get("/callback", response_class=HTMLResponse)
def callback(
    request: Request,
    session: Session = Depends(sesion_clinica),
    code: str = "",
    state: str = "",
    error: str = "",
):
    if error:
        return _html("Google no autorizó", f"Google respondió: {error}.", ok=False)
    if not code or not state:
        return _html("Falta la respuesta de Google", "No llegó el código de autorización.", ok=False)

    usuario_sesion_id: int | None = None
    try:
        usuario_sesion_id = usuario_desde_cookie(session, request)
    except HTTPException:
        usuario_sesion_id = None

    pendiente_path = OAUTH_PENDING_DIR / f"{state}.json"
    if not pendiente_path.is_file():
        return _html("Autorización inválida", "No hay una autorización de Google en curso o ya se usó.", ok=False)
    try:
        pendiente = json.loads(pendiente_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _html("Autorización inválida", "El estado OAuth está corrupto.", ok=False)

    usuario_id = int(pendiente.get("usuario_id") or 0)
    usuario = session.get(Usuario, usuario_id) if usuario_id else None
    if usuario is None or not usuario.activo or (usuario.estado_cuenta or "").strip().casefold() != "aprobado":
        return _html("Cuenta no habilitada", "Tu usuario ya no está activo y aprobado en StudyFlow.", ok=False)
    if not bool(usuario.correo_institucional_confirmado and (usuario.correo_institucional or "").strip()):
        return _html("Correo no confirmado", CORREO_NO_CONFIRMADO, ok=False)
    if usuario_sesion_id is not None and int(usuario_sesion_id) != usuario_id:
        return _html(
            "Sesión distinta",
            "La sesión de StudyFlow no coincide con quien inició Conectar cuenta Google. Cerrá esta pestaña y repetí desde Mi cuenta.",
            ok=False,
        )

    try:
        resultado = completar_autorizacion(
            code=code,
            state=state,
            usuario_sesion_id=usuario_sesion_id,
            correo_institucional=usuario.correo_institucional or "",
        )
    except CuentaGoogleError as exc:
        return _html("No se pudo vincular Google", str(exc), ok=False)
    except Exception as exc:
        return _html("No se pudo vincular Google", str(exc), ok=False)

    if not resultado.get("ok"):
        return _html("Cuenta Google distinta", resultado.get("mensaje") or CUENTA_DISTINTA, ok=False)

    usuario.cuenta_google_calendar = str(resultado.get("cuenta_google") or "")
    session.commit()
    return _html(
        "Cuenta Google conectada",
        f"Quedó vinculada {resultado.get('cuenta_google')} a tu usuario. Drive y Screening siguen en solo lectura. "
        "La importación central de Agenda del centro es una integración aparte.",
        ok=True,
    )


@router.post("/desconectar")
def desconectar(
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    usuario = _exigir_aprobado(session, ctx)
    resultado = desconectar_cuenta(usuario.id)
    # Si era SC, también se quita la escritura de Calendar (token personal).
    desconectar_escritura(usuario.id)
    usuario.cuenta_google_calendar = ""
    session.commit()
    return {
        **resultado,
        "estado": "sin_conectar",
        "cuenta_google": "",
        "mensaje": "Cuenta Google desconectada en el servidor.",
        "drive_readonly": True,
        "screening_readonly": True,
    }


@router.post("/habilitar-escritura-calendar")
def habilitar_escritura_calendar(
    session: Session = Depends(sesion_clinica),
    ctx: ContextoCentro = Depends(contexto_escritura_calendar),
):
    """Solo SC aprobado: pide calendar.events para Agendar/Reprogramar con su token."""
    usuario = _exigir_aprobado(session, ctx)
    roles = roles_de(session, ctx.centro_id, usuario.id)
    if "coordinador" not in roles:
        raise HTTPException(
            status_code=403,
            detail="solo un Study Coordinator aprobado puede habilitar Agendar y Reprogramar",
        )
    if not bool(usuario.correo_institucional_confirmado and (usuario.correo_institucional or "").strip()):
        raise HTTPException(status_code=403, detail=CORREO_NO_CONFIRMADO)
    vinculo = estado_vinculo(
        usuario.id,
        correo_institucional=usuario.correo_institucional or "",
        correo_confirmado=True,
        cuenta_google_db=usuario.cuenta_google_calendar or "",
    )
    if not vinculo.get("conectado"):
        raise HTTPException(
            status_code=409,
            detail="primero conectá tu cuenta Google desde Mi cuenta",
        )
    try:
        url = enlace_escritura(
            usuario.id,
            correo_institucional=usuario.correo_institucional or "",
        )
    except CalendarOAuthError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    correo = (usuario.correo_institucional or "").strip()
    return {
        "url": url,
        "usuario_id": usuario.id,
        "correo_institucional": correo,
        "mensaje": (
            f"Se abre Google para Agendar/Reprogramar con {correo}. "
            "Si muestra la cuenta personal, cambiá a la institucional antes de Continuar."
        ),
    }


@router.get("/callback-escritura", response_class=HTMLResponse)
def callback_escritura_alias():
    """La escritura sigue en /api/clinical/calendar/callback (documentado)."""
    return _html(
        "Usá el flujo de Coordinación/Mi cuenta",
        "La autorización de escritura de Calendar vuelve a /api/clinical/calendar/callback.",
        ok=False,
    )
