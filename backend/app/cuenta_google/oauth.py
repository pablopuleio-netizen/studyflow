"""OAuth de cuenta Google por usuario aprobado.

Tokens solo en el servidor. La importación central de Agenda del centro no usa estos tokens.
Drive y Screening se piden en solo lectura según el rol.
"""

from __future__ import annotations

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from ..calendar.google_client import BACKEND_ROOT, DEFAULT_CREDENTIALS

USER_TOKENS_DIR = BACKEND_ROOT / "secrets" / "google_user_tokens"
OAUTH_PENDING_DIR = USER_TOKENS_DIR / "oauth_pending"
REDIRECT_URI = "http://localhost:8000/api/cuenta/google/callback"

SCOPE_OPENID = "openid"
SCOPE_EMAIL = "https://www.googleapis.com/auth/userinfo.email"
SCOPE_PROFILE = "https://www.googleapis.com/auth/userinfo.profile"
SCOPE_CALENDAR_READONLY = "https://www.googleapis.com/auth/calendar.readonly"
SCOPE_DRIVE_META = "https://www.googleapis.com/auth/drive.metadata.readonly"
SCOPE_DRIVE = "https://www.googleapis.com/auth/drive.readonly"
SCOPE_DOCS = "https://www.googleapis.com/auth/documents.readonly"
SCOPE_SHEETS = "https://www.googleapis.com/auth/spreadsheets.readonly"

SCOPES_IDENTIDAD = (SCOPE_OPENID, SCOPE_EMAIL, SCOPE_PROFILE)
SCOPES_DRIVE_LECTURA = (SCOPE_DRIVE_META, SCOPE_DRIVE, SCOPE_DOCS, SCOPE_SHEETS)

# Lectura según funciones típicas del rol. Escritura de Calendar se pide aparte (SC).
LECTURA_POR_ROL: dict[str, tuple[str, ...]] = {
    "coordinador": (SCOPE_CALENDAR_READONLY, *SCOPES_DRIVE_LECTURA),
    "investigador": (SCOPE_CALENDAR_READONLY,),
    "subinvestigador": (SCOPE_CALENDAR_READONLY,),
    "laboratorio": (),
    "farmaceutico": (),
    "administrador": (SCOPE_CALENDAR_READONLY, *SCOPES_DRIVE_LECTURA),
}

ESTADO_SIN_CONECTAR = "sin_conectar"
ESTADO_CONECTADO = "conectado"
ESTADO_REQUIERE_RECONEXION = "requiere_reconexion"

CUENTA_DISTINTA = (
    "La cuenta Google que elegiste no coincide con tu correo institucional confirmado. "
    "No se guardó la autorización. La conexión anterior, si existía, quedó intacta."
)
OAUTH_NO_CONFIGURADO = (
    "Falta la configuración OAuth de Google (secrets/google_credentials.json "
    f"y el redirect URI {REDIRECT_URI})."
)


class CuentaGoogleError(Exception):
    """Error controlado del vínculo Google."""


def normalizar_correo(valor: str | None) -> str:
    return (valor or "").strip().casefold()


def correos_coinciden(a: str | None, b: str | None) -> bool:
    na, nb = normalizar_correo(a), normalizar_correo(b)
    return bool(na) and na == nb


def token_path(usuario_id: int, tokens_dir: Path = USER_TOKENS_DIR) -> Path:
    return tokens_dir / f"{int(usuario_id)}.json"


def meta_path(usuario_id: int, tokens_dir: Path = USER_TOKENS_DIR) -> Path:
    return tokens_dir / f"{int(usuario_id)}.meta.json"


def scopes_lectura_para_roles(roles: set[str] | list[str] | tuple[str, ...]) -> list[str]:
    """Identidad + permisos de lectura habilitados para los roles del usuario."""
    pedidos: list[str] = list(SCOPES_IDENTIDAD)
    vistos = set(pedidos)
    for rol in roles:
        for scope in LECTURA_POR_ROL.get((rol or "").strip().casefold(), ()):
            if scope not in vistos:
                pedidos.append(scope)
                vistos.add(scope)
    return pedidos


def guardar_meta(usuario_id: int, cuenta_google: str, scopes: list[str], tokens_dir: Path = USER_TOKENS_DIR) -> dict:
    tokens_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "usuario_id": int(usuario_id),
        "cuenta_google": (cuenta_google or "").strip(),
        "scopes": list(scopes),
        "autorizado_en": datetime.now(timezone.utc).isoformat(),
    }
    meta_path(usuario_id, tokens_dir).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def leer_meta(usuario_id: int, tokens_dir: Path = USER_TOKENS_DIR) -> dict | None:
    path = meta_path(usuario_id, tokens_dir)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if int(data.get("usuario_id") or 0) != int(usuario_id):
        return None
    return data


def _pending_path(state: str) -> Path:
    return OAUTH_PENDING_DIR / f"{state}.json"


def _hints_cuenta(correo_institucional: str) -> dict[str, str]:
    """Fuerza la cuenta institucional en el consentimiento de Google (no la personal)."""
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
    roles: set[str] | list[str],
    *,
    correo_institucional: str = "",
    credentials_file: Path = DEFAULT_CREDENTIALS,
) -> str:
    if not credentials_file.is_file():
        raise CuentaGoogleError(OAUTH_NO_CONFIGURADO)
    from google_auth_oauthlib.flow import Flow

    scopes = scopes_lectura_para_roles(roles)
    flujo = Flow.from_client_secrets_file(str(credentials_file), scopes=scopes)
    flujo.redirect_uri = REDIRECT_URI
    state = secrets.token_urlsafe(24)
    # Google exige include_granted_scopes en minúsculas ("true"/"false"); True → "True" falla.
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
                "scopes": scopes,
                "proposito": "cuenta",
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
        raise CuentaGoogleError("no hay una autorización de Google en curso o ya se usó")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        path.unlink(missing_ok=True)
        raise CuentaGoogleError("el estado OAuth está corrupto") from exc
    if (data.get("state") or "") != state:
        raise CuentaGoogleError("la respuesta de Google no coincide con la solicitud")
    path.unlink(missing_ok=True)
    return data


def correo_desde_credenciales(credentials) -> str:
    """Correo de la cuenta Google autorizada (userinfo)."""
    from googleapiclient.discovery import build

    try:
        info = build("oauth2", "v2", credentials=credentials, cache_discovery=False).userinfo().get().execute()
    except Exception:
        return ""
    return str(info.get("email") or "").strip()


def _fetch_token(flujo, code: str) -> None:
    """Intercambia el code. Con include_granted_scopes Google puede devolver scopes extras
    (p. ej. Drive de una autorización previa del mismo mail) y oauthlib falla sin relajar."""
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


def completar_autorizacion(
    *,
    code: str,
    state: str,
    usuario_sesion_id: int | None,
    correo_institucional: str,
    credentials_file: Path = DEFAULT_CREDENTIALS,
    tokens_dir: Path = USER_TOKENS_DIR,
) -> dict:
    pendiente = consumir_pendiente(state)
    usuario_id = int(pendiente.get("usuario_id") or 0)
    scopes_esperados = list(pendiente.get("scopes") or scopes_lectura_para_roles([]))
    if usuario_id <= 0:
        raise CuentaGoogleError("la autorización no identifica al usuario de StudyFlow")
    # El state OAuth (one-time) ya ata el flujo al usuario que inició Conectar.
    # La cookie puede faltar si el front está en 127.0.0.1 y el callback en localhost.
    if usuario_sesion_id is not None and int(usuario_sesion_id) != usuario_id:
        raise CuentaGoogleError("la sesión autenticada no coincide con quien inició Conectar cuenta Google")
    if not credentials_file.is_file():
        raise CuentaGoogleError(OAUTH_NO_CONFIGURADO)
    if not normalizar_correo(correo_institucional):
        raise CuentaGoogleError("el administrador todavía no confirmó tu correo institucional")

    from google_auth_oauthlib.flow import Flow

    flujo = Flow.from_client_secrets_file(str(credentials_file), scopes=scopes_esperados)
    flujo.redirect_uri = REDIRECT_URI
    _fetch_token(flujo, code)
    credentials = flujo.credentials
    cuenta = correo_desde_credenciales(credentials)
    if not correos_coinciden(cuenta, correo_institucional):
        return {
            "ok": False,
            "usuario_id": usuario_id,
            "cuenta_google": cuenta,
            "correo_institucional": correo_institucional,
            "mensaje": CUENTA_DISTINTA,
            "token_guardado": False,
        }

    path = token_path(usuario_id, tokens_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(credentials.to_json(), encoding="utf-8")
    concedidos = list(credentials.scopes or scopes_esperados)
    guardar_meta(usuario_id, cuenta, concedidos, tokens_dir=tokens_dir)
    return {
        "ok": True,
        "usuario_id": usuario_id,
        "cuenta_google": cuenta,
        "correo_institucional": correo_institucional,
        "scopes": concedidos,
        "mensaje": "Tu cuenta Google quedó vinculada a StudyFlow.",
        "token_guardado": True,
    }


def desconectar_cuenta(usuario_id: int, tokens_dir: Path = USER_TOKENS_DIR) -> dict:
    token = token_path(usuario_id, tokens_dir)
    meta = meta_path(usuario_id, tokens_dir)
    habia = token.is_file() or meta.is_file()
    token.unlink(missing_ok=True)
    meta.unlink(missing_ok=True)
    return {"ok": True, "desconectado": True, "habia_token": habia, "usuario_id": int(usuario_id)}


def token_usable(
    usuario_id: int,
    *,
    tokens_dir: Path = USER_TOKENS_DIR,
    credentials_file: Path = DEFAULT_CREDENTIALS,
    scopes: list[str] | None = None,
) -> bool:
    path = token_path(usuario_id, tokens_dir)
    if not credentials_file.is_file() or not path.is_file():
        return False
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        pedidos = scopes or list(SCOPES_IDENTIDAD)
        credentials = Credentials.from_authorized_user_file(str(path), pedidos)
        if credentials.valid:
            return True
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            path.write_text(credentials.to_json(), encoding="utf-8")
            return True
    except Exception:
        return False
    return False


def estado_vinculo(
    usuario_id: int,
    *,
    correo_institucional: str = "",
    correo_confirmado: bool = False,
    cuenta_google_db: str = "",
    tokens_dir: Path = USER_TOKENS_DIR,
    credentials_file: Path = DEFAULT_CREDENTIALS,
) -> dict:
    meta = leer_meta(usuario_id, tokens_dir=tokens_dir) or {}
    cuenta = (cuenta_google_db or meta.get("cuenta_google") or "").strip()
    hay_token = token_path(usuario_id, tokens_dir).is_file()
    usable = token_usable(usuario_id, tokens_dir=tokens_dir, credentials_file=credentials_file) if hay_token else False

    if not hay_token:
        estado = ESTADO_SIN_CONECTAR
        mensaje = "Sin conectar. Vinculá tu cuenta Google institucional desde Mi cuenta."
    elif not usable:
        estado = ESTADO_REQUIERE_RECONEXION
        mensaje = "Requiere reconexión. El vínculo con Google venció o quedó inválido."
    elif correo_confirmado and cuenta and not correos_coinciden(cuenta, correo_institucional):
        estado = ESTADO_REQUIERE_RECONEXION
        mensaje = "Requiere reconexión. La cuenta Google ya no coincide con el correo institucional confirmado."
    else:
        estado = ESTADO_CONECTADO
        mensaje = None

    return {
        "estado": estado,
        "conectado": estado == ESTADO_CONECTADO,
        "cuenta_google": cuenta,
        "correo_institucional": (correo_institucional or "").strip(),
        "correo_confirmado": bool(correo_confirmado),
        "scopes": list(meta.get("scopes") or []),
        "mensaje": mensaje,
        "token_en_servidor": hay_token,
    }
