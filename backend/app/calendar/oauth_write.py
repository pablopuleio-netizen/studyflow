"""OAuth de escritura Calendar desde el navegador (por SC).

Tokens solo en el servidor. Drive y Screening no intervienen.
"""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from .google_client import DEFAULT_CREDENTIALS
from .write_client import (
    WRITE_SCOPE,
    WRITE_SCOPES,
    WRITE_TOKENS_DIR,
    CalendarWriteClient,
    guardar_vinculo_google,
    leer_vinculo_google,
    meta_path_para_usuario,
    token_path_para_usuario,
)

REDIRECT_URI = "http://localhost:8000/api/clinical/calendar/callback"
OAUTH_PENDING_DIR = WRITE_TOKENS_DIR / "oauth_pending"

ESTADO_SIN_CONECTAR = "sin_conectar"
ESTADO_CONECTADO = "conectado"
ESTADO_REQUIERE_RECONEXION = "requiere_reconexion"

CUENTA_DISTINTA = (
    "La cuenta Google que elegiste no coincide con tu correo institucional confirmado. "
    "No se guardó la autorización. La conexión anterior, si existía, quedó intacta."
)
OAUTH_NO_CONFIGURADO = (
    "Falta la configuración OAuth de Google Calendar (secrets/google_credentials.json "
    "y el redirect URI http://localhost:8000/api/clinical/calendar/callback)."
)


class CalendarOAuthError(Exception):
    """Error controlado del flujo OAuth de escritura."""


def normalizar_correo(valor: str | None) -> str:
    return (valor or "").strip().casefold()


def correos_coinciden(a: str | None, b: str | None) -> bool:
    na, nb = normalizar_correo(a), normalizar_correo(b)
    return bool(na) and na == nb


def _pending_path(state: str) -> Path:
    return OAUTH_PENDING_DIR / f"{state}.json"


def _hints_cuenta(correo_institucional: str) -> dict[str, str]:
    """Prefiere la cuenta institucional en el consentimiento (login_hint / hd)."""
    correo = normalizar_correo(correo_institucional)
    if not correo:
        return {}
    hints: dict[str, str] = {"login_hint": correo}
    if "@" in correo:
        dominio = correo.split("@", 1)[1]
        if dominio and dominio not in {"gmail.com", "googlemail.com"}:
            hints["hd"] = dominio
    return hints


def enlace_consentimiento(
    usuario_id: int,
    credentials_file: Path = DEFAULT_CREDENTIALS,
    *,
    correo_institucional: str = "",
) -> str:
    """Arma la URL de Google. No abre el navegador ni guarda el token."""
    if not credentials_file.is_file():
        raise CalendarOAuthError(OAUTH_NO_CONFIGURADO)
    from google_auth_oauthlib.flow import Flow

    flujo = Flow.from_client_secrets_file(str(credentials_file), scopes=list(WRITE_SCOPES))
    flujo.redirect_uri = REDIRECT_URI
    state = secrets.token_urlsafe(24)
    # Google exige include_granted_scopes en minúsculas; True se serializa como "True" y falla.
    url, state_devuelto = flujo.authorization_url(
        access_type="offline",
        prompt="consent select_account",
        include_granted_scopes="true",
        state=state,
        **_hints_cuenta(correo_institucional),
    )
    state = state_devuelto or state
    OAUTH_PENDING_DIR.mkdir(parents=True, exist_ok=True)
    _pending_path(state).write_text(
        json.dumps(
            {
                "state": state,
                "usuario_id": int(usuario_id),
                "creado_en": datetime.now(timezone.utc).isoformat(),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return url


def consumir_pendiente(state: str) -> dict:
    path = _pending_path(state or "")
    if not path.is_file():
        raise CalendarOAuthError("no hay una autorización de Calendar en curso o ya se usó")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        path.unlink(missing_ok=True)
        raise CalendarOAuthError("el estado OAuth está corrupto") from exc
    if (data.get("state") or "") != state:
        raise CalendarOAuthError("la respuesta de Google no coincide con la solicitud")
    path.unlink(missing_ok=True)
    return data


def cuenta_google_desde_credenciales(credentials, credentials_file: Path = DEFAULT_CREDENTIALS) -> str:
    """Lee el correo/id de la cuenta Google autorizada (primary calendar)."""
    from googleapiclient.discovery import build

    service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
    client = CalendarWriteClient(credentials_file=credentials_file, token_file=Path("__unused__"))
    return client.cuenta_google_del_servicio(service)


def completar_autorizacion(
    *,
    code: str,
    state: str,
    usuario_sesion_id: int | None,
    correo_institucional: str,
    credentials_file: Path = DEFAULT_CREDENTIALS,
    tokens_dir: Path = WRITE_TOKENS_DIR,
) -> dict:
    """Intercambia el code. Solo guarda el token si la cuenta Google = correo institucional del SC."""
    pendiente = consumir_pendiente(state)
    usuario_id = int(pendiente.get("usuario_id") or 0)
    if usuario_id <= 0:
        raise CalendarOAuthError("la autorización no identifica al Study Coordinator")
    # State one-time basta para atar el flujo; la cookie puede no viajar 127.0.0.1 ↔ localhost.
    if usuario_sesion_id is not None and int(usuario_sesion_id) != usuario_id:
        raise CalendarOAuthError(
            "la sesión autenticada no coincide con el Study Coordinator que inició Conectar Google Calendar"
        )
    if not credentials_file.is_file():
        raise CalendarOAuthError(OAUTH_NO_CONFIGURADO)
    if not normalizar_correo(correo_institucional):
        raise CalendarOAuthError("el administrador todavía no confirmó el correo institucional de este SC")

    from google_auth_oauthlib.flow import Flow

    flujo = Flow.from_client_secrets_file(str(credentials_file), scopes=list(WRITE_SCOPES))
    flujo.redirect_uri = REDIRECT_URI
    # Misma cuenta puede traer scopes previos (lectura/Drive); oauthlib debe aceptar el conjunto ampliado.
    import os

    previo = os.environ.get("OAUTHLIB_RELAX_TOKEN_SCOPE")
    os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = "1"
    try:
        flujo.fetch_token(code=code)
    finally:
        if previo is None:
            os.environ.pop("OAUTHLIB_RELAX_TOKEN_SCOPE", None)
        else:
            os.environ["OAUTHLIB_RELAX_TOKEN_SCOPE"] = previo
    credentials = flujo.credentials
    if WRITE_SCOPE not in set(credentials.scopes or []):
        raise CalendarOAuthError("Google no concedió el alcance de escritura en Calendar")

    cuenta = cuenta_google_desde_credenciales(credentials, credentials_file=credentials_file)
    if not correos_coinciden(cuenta, correo_institucional):
        return {
            "ok": False,
            "usuario_id": usuario_id,
            "cuenta_google": cuenta,
            "correo_institucional": correo_institucional,
            "mensaje": CUENTA_DISTINTA,
            "token_guardado": False,
        }

    token_path = token_path_para_usuario(usuario_id, tokens_dir)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    guardar_vinculo_google(usuario_id, cuenta, tokens_dir=tokens_dir)
    return {
        "ok": True,
        "usuario_id": usuario_id,
        "cuenta_google": cuenta,
        "correo_institucional": correo_institucional,
        "mensaje": "Quedó habilitada la escritura de Calendar (Agendar/Reprogramar) para este Study Coordinator.",
        "token_guardado": True,
    }


def desconectar(usuario_id: int, tokens_dir: Path = WRITE_TOKENS_DIR) -> dict:
    """Borra el token del SC en el servidor. No toca Drive ni Screening."""
    token = token_path_para_usuario(usuario_id, tokens_dir)
    meta = meta_path_para_usuario(usuario_id, tokens_dir)
    habia = token.is_file() or meta.is_file()
    token.unlink(missing_ok=True)
    meta.unlink(missing_ok=True)
    return {"ok": True, "desconectado": True, "habia_token": habia, "usuario_id": int(usuario_id)}


def token_usable(usuario_id: int, tokens_dir: Path = WRITE_TOKENS_DIR, credentials_file: Path = DEFAULT_CREDENTIALS) -> bool:
    token = token_path_para_usuario(usuario_id, tokens_dir)
    if not credentials_file.is_file() or not token.is_file():
        return False
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        credentials = Credentials.from_authorized_user_file(str(token), WRITE_SCOPES)
        if credentials.valid and WRITE_SCOPE in set(credentials.scopes or WRITE_SCOPES):
            return True
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            token.write_text(credentials.to_json(), encoding="utf-8")
            return True
    except Exception:
        return False
    return False


def estado_conexion(
    usuario_id: int,
    *,
    correo_institucional: str = "",
    correo_confirmado: bool = False,
    cuenta_google_db: str = "",
    tokens_dir: Path = WRITE_TOKENS_DIR,
    credentials_file: Path = DEFAULT_CREDENTIALS,
) -> dict:
    """Estados: sin_conectar | conectado | requiere_reconexion."""
    vinculo = leer_vinculo_google(usuario_id, tokens_dir=tokens_dir) or {}
    cuenta = (cuenta_google_db or vinculo.get("cuenta_google") or "").strip()
    token = token_path_para_usuario(usuario_id, tokens_dir)
    hay_token = token.is_file()
    usable = token_usable(usuario_id, tokens_dir=tokens_dir, credentials_file=credentials_file) if hay_token else False

    if not hay_token:
        estado = ESTADO_SIN_CONECTAR
        mensaje = "Sin conectar. Autorizá tu cuenta Google institucional para agendar o reprogramar."
    elif not usable:
        estado = ESTADO_REQUIERE_RECONEXION
        mensaje = "Requiere reconexión. El token de Google Calendar venció o quedó inválido."
    elif correo_confirmado and cuenta and not correos_coinciden(cuenta, correo_institucional):
        estado = ESTADO_REQUIERE_RECONEXION
        mensaje = (
            "Requiere reconexión. La cuenta Google vinculada ya no coincide con el correo institucional confirmado."
        )
    else:
        estado = ESTADO_CONECTADO
        mensaje = None

    return {
        "estado": estado,
        "conectado": estado == ESTADO_CONECTADO,
        "cuenta_google": cuenta,
        "correo_institucional": (correo_institucional or "").strip(),
        "correo_confirmado": bool(correo_confirmado),
        "mensaje": mensaje,
        "token_en_servidor": hay_token,
    }
