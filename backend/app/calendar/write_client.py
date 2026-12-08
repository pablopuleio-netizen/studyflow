"""Escritura en Google Calendar. Token y scopes separados del cliente de solo lectura.

No toca Drive ni Screening. Respeta el accessRole de la cuenta institucional en cada calendario.
"""

from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from googleapiclient.errors import HttpError

from .google_client import (
    BACKEND_ROOT,
    DEFAULT_CREDENTIALS,
    GoogleCalendarClient,
    NOT_CONNECTED,
    CalendarNotConnected,
    TokenExpired,
    _clave_evento,
    _parse_google_moment,
    event_date_name,
)
from .models import RawCalendarEvent
from .registry import SOURCES, resolve_study

WRITE_SCOPE = "https://www.googleapis.com/auth/calendar.events"
WRITE_SCOPES = [WRITE_SCOPE]
WRITE_TOKENS_DIR = BACKEND_ROOT / "secrets" / "google_calendar_write_tokens"
# Legado: un solo token compartido. Ya no se usa para llamadas de SC; cada SC tiene el suyo.
DEFAULT_WRITE_TOKEN = BACKEND_ROOT / "secrets" / "google_calendar_write_token.json"

SIN_PERMISO_EDICION = (
    "Tu cuenta Google solo tiene lectura en este calendario. "
    "Pedí permiso de edición al administrador del calendario o usá una cuenta con acceso de escritura."
)
SIN_ESCRITURA_CONECTADA = (
    "Tu cuenta Google de Study Coordinator todavía no autorizó la escritura en Calendar. "
    "Autorizá el token de escritura de este SC (no se comparte con otros usuarios)."
)
ROLES_EDICION = {"owner", "writer"}


def token_path_para_usuario(usuario_id: int, tokens_dir: Path = WRITE_TOKENS_DIR) -> Path:
    """Un archivo de token OAuth por SC. No se reutiliza el de otro usuario."""
    return tokens_dir / f"{int(usuario_id)}.json"


def meta_path_para_usuario(usuario_id: int, tokens_dir: Path = WRITE_TOKENS_DIR) -> Path:
    return tokens_dir / f"{int(usuario_id)}.meta.json"


def guardar_vinculo_google(usuario_id: int, cuenta_google: str, tokens_dir: Path = WRITE_TOKENS_DIR) -> dict:
    """Registra qué cuenta Google autorizó el token de este SC."""
    tokens_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "usuario_id": int(usuario_id),
        "cuenta_google": (cuenta_google or "").strip(),
        "autorizado_en": datetime.now(timezone.utc).isoformat(),
    }
    meta_path_para_usuario(usuario_id, tokens_dir).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def leer_vinculo_google(usuario_id: int, tokens_dir: Path = WRITE_TOKENS_DIR) -> dict | None:
    path = meta_path_para_usuario(usuario_id, tokens_dir)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    if int(data.get("usuario_id") or 0) != int(usuario_id):
        return None
    return data


class CalendarWriteDenied(Exception):
    """La cuenta no puede editar ese calendario."""


class CalendarWriteClient:
    """Inserta y actualiza eventos con el token OAuth del SC que llama (uno por usuario)."""

    def __init__(
        self,
        credentials_file: Path = DEFAULT_CREDENTIALS,
        token_file: Path | None = None,
        timezone: str = "America/Argentina/Buenos_Aires",
        reader: GoogleCalendarClient | None = None,
        usuario_id: int | None = None,
    ) -> None:
        self.credentials_file = credentials_file
        self.usuario_id = usuario_id
        if token_file is not None:
            self.token_file = token_file
        elif usuario_id is not None:
            self.token_file = token_path_para_usuario(usuario_id)
        else:
            # Solo para herramientas locales; las APIs deben pasar usuario_id.
            self.token_file = DEFAULT_WRITE_TOKEN
        self.zone = ZoneInfo(timezone)
        self.reader = reader or GoogleCalendarClient()

    def connected(self) -> bool:
        return self.credentials_file.is_file() and self.token_file.is_file()

    def access_role(self, calendar_id: str) -> str:
        service = self._service()
        try:
            payload = service.calendarList().get(calendarId=calendar_id).execute()
        except HttpError as error:
            status = getattr(getattr(error, "resp", None), "status", None)
            if status in {403, 404}:
                return "none"
            raise
        return str(payload.get("accessRole") or "none").casefold()

    def puede_editar(self, calendar_id: str) -> bool:
        return self.access_role(calendar_id) in ROLES_EDICION

    def exigir_edicion(self, calendar_id: str) -> None:
        if not self.puede_editar(calendar_id):
            raise CalendarWriteDenied(SIN_PERMISO_EDICION)

    def crear_evento(
        self,
        *,
        calendar_id: str,
        summary: str,
        description: str,
        day: date,
        hora_inicio: str,
        hora_fin: str | None = None,
    ) -> dict:
        self.exigir_edicion(calendar_id)
        start, end = self._ventana(day, hora_inicio, hora_fin)
        body = {
            "summary": summary.strip(),
            "description": (description or "").strip(),
            "start": {"dateTime": start.isoformat(), "timeZone": str(self.zone)},
            "end": {"dateTime": end.isoformat(), "timeZone": str(self.zone)},
        }
        try:
            created = self._service().events().insert(calendarId=calendar_id, body=body).execute()
        except HttpError as error:
            raise self._traducir_http(error) from error
        return created

    def actualizar_evento(
        self,
        *,
        calendar_id: str,
        event_id: str,
        day: date | None = None,
        hora_inicio: str | None = None,
        hora_fin: str | None = None,
        summary: str | None = None,
        description: str | None = None,
    ) -> dict:
        self.exigir_edicion(calendar_id)
        service = self._service()
        try:
            actual = service.events().get(calendarId=calendar_id, eventId=event_id).execute()
        except HttpError as error:
            raise self._traducir_http(error) from error
        body: dict = {}
        if summary is not None:
            body["summary"] = summary.strip()
        if description is not None:
            body["description"] = description.strip()
        if day is not None or hora_inicio is not None:
            inicio_actual = _parse_google_moment(actual.get("start"), self.zone)
            if isinstance(inicio_actual, datetime):
                dia = day or inicio_actual.date()
                hora = hora_inicio or inicio_actual.strftime("%H:%M")
            else:
                dia = day or (inicio_actual if isinstance(inicio_actual, date) else date.today())
                hora = hora_inicio or "08:00"
            fin_actual = _parse_google_moment(actual.get("end"), self.zone)
            if hora_fin:
                fin_txt = hora_fin
            elif isinstance(fin_actual, datetime) and isinstance(inicio_actual, datetime):
                delta = fin_actual - inicio_actual
                start_dt, _ = self._ventana(dia, hora, None)
                end_dt = start_dt + (delta if delta.total_seconds() > 0 else timedelta(minutes=30))
                body["start"] = {"dateTime": start_dt.isoformat(), "timeZone": str(self.zone)}
                body["end"] = {"dateTime": end_dt.isoformat(), "timeZone": str(self.zone)}
                try:
                    return service.events().patch(calendarId=calendar_id, eventId=event_id, body=body).execute()
                except HttpError as error:
                    raise self._traducir_http(error) from error
            else:
                fin_txt = None
            start_dt, end_dt = self._ventana(dia, hora, fin_txt)
            body["start"] = {"dateTime": start_dt.isoformat(), "timeZone": str(self.zone)}
            body["end"] = {"dateTime": end_dt.isoformat(), "timeZone": str(self.zone)}
        if not body:
            return actual
        try:
            return service.events().patch(calendarId=calendar_id, eventId=event_id, body=body).execute()
        except HttpError as error:
            raise self._traducir_http(error) from error

    def evento_a_raw(self, calendar_id: str, calendar_name: str, payload: dict) -> RawCalendarEvent:
        start = _parse_google_moment(payload.get("start"), self.zone) or datetime.now(self.zone)
        end = _parse_google_moment(payload.get("end"), self.zone)
        return RawCalendarEvent(
            calendar_id=calendar_id,
            calendar_name=calendar_name,
            event_id=str(payload.get("id") or ""),
            summary=str(payload.get("summary") or ""),
            description=str(payload.get("description") or ""),
            start=start,
            end=end,
            updated=str(payload.get("updated") or ""),
        )

    def calendar_id_para_protocolo(self, protocolo: str) -> str | None:
        texto = (protocolo or "").strip().casefold()
        for source in SOURCES:
            if source.estudio.strip().casefold() == texto:
                return source.calendar_id
        return None

    def _ventana(self, day: date, hora_inicio: str, hora_fin: str | None) -> tuple[datetime, datetime]:
        inicio = self._parse_hora(day, hora_inicio)
        if hora_fin:
            fin = self._parse_hora(day, hora_fin)
            if fin <= inicio:
                fin = inicio + timedelta(minutes=30)
            return inicio, fin
        return inicio, inicio + timedelta(minutes=30)

    def _parse_hora(self, day: date, valor: str) -> datetime:
        limpio = (valor or "").strip().replace(".", ":")
        partes = limpio.split(":")
        if len(partes) < 2:
            raise ValueError("indicá la hora como HH:MM")
        hora = time(hour=int(partes[0]), minute=int(partes[1]))
        return datetime.combine(day, hora, self.zone)

    def _traducir_http(self, error: HttpError) -> Exception:
        status = getattr(getattr(error, "resp", None), "status", None)
        if status in {401, 403}:
            return CalendarWriteDenied(SIN_PERMISO_EDICION)
        if status in {404, 410}:
            return ValueError("el evento de Calendar ya no existe o fue cancelado")
        return ValueError(f"Google Calendar no pudo guardar el cambio ({status or 'error'})")

    def _service(self, allow_interactive: bool = False):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        if not self.credentials_file.is_file():
            raise CalendarNotConnected(NOT_CONNECTED)
        credentials = None
        if self.token_file.is_file():
            credentials = Credentials.from_authorized_user_file(str(self.token_file), WRITE_SCOPES)
        if credentials and credentials.valid and WRITE_SCOPE in set(credentials.scopes or WRITE_SCOPES):
            return build("calendar", "v3", credentials=credentials, cache_discovery=False)
        if credentials and credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
            except Exception as error:
                raise TokenExpired(str(error)) from error
        elif not (credentials and credentials.valid):
            if not allow_interactive:
                raise TokenExpired(SIN_ESCRITURA_CONECTADA)
            from google_auth_oauthlib.flow import InstalledAppFlow

            flow = InstalledAppFlow.from_client_secrets_file(str(self.credentials_file), WRITE_SCOPES)
            credentials = flow.run_local_server(port=0, open_browser=True)
        else:
            raise TokenExpired(SIN_ESCRITURA_CONECTADA)
        if WRITE_SCOPE not in set(credentials.scopes or []):
            raise TokenExpired(SIN_ESCRITURA_CONECTADA)
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(credentials.to_json(), encoding="utf-8")
        service = build("calendar", "v3", credentials=credentials, cache_discovery=False)
        if allow_interactive and self.usuario_id is not None:
            cuenta = self.cuenta_google_del_servicio(service)
            if cuenta:
                guardar_vinculo_google(self.usuario_id, cuenta)
        return service

    def cuenta_google_del_servicio(self, service=None) -> str:
        """Identifica la cuenta Google del token (primary calendar id / summary)."""
        svc = service or self._service()
        try:
            primary = svc.calendars().get(calendarId="primary").execute()
        except Exception:
            return ""
        return str(primary.get("id") or primary.get("summary") or "").strip()


def default_write_client(usuario_id: int | None = None) -> CalendarWriteClient:
    """Cliente de escritura ligado al SC. Sin usuario_id no hay token de API compartido."""
    if usuario_id is None:
        raise CalendarWriteDenied(SIN_ESCRITURA_CONECTADA)
    return CalendarWriteClient(usuario_id=int(usuario_id))


def parse_cita_id(cita_id: str) -> tuple[str, str, str]:
    """Devuelve (calendar_id, event_id, sufijo) desde Visit.id."""
    base, _, sufijo = str(cita_id).partition("#")
    calendar_id, _, event_id = base.partition("|")
    if not calendar_id or not event_id:
        raise ValueError("la cita no tiene un evento de Calendar vinculado")
    return calendar_id, event_id, (f"#{sufijo}" if sufijo else "")
