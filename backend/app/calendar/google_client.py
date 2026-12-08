import json
import os
import re
import threading
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from ..models import Alert, CoordinationItem, DayAgenda, Visit
from .agenda_store import load_agenda, save_agenda
from .models import RawCalendarEvent
from .audit_log import commit_audit_batch, known_revision
from .normalizer import calendar_indications, extract_logistics, normalize_event

_SYNC_LOCK = threading.Lock()

READONLY_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
SCOPES = [READONLY_SCOPE]
NOT_CONNECTED = "Google Calendar todavía no está conectado"

BACKEND_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CREDENTIALS = BACKEND_ROOT / "secrets" / "google_credentials.json"
DEFAULT_TOKEN = BACKEND_ROOT / "secrets" / "google_token.json"
DEFAULT_AUDIT_DIR = BACKEND_ROOT / "secrets" / "audit"
DEFAULT_ENABLED = BACKEND_ROOT / "config" / "enabled_calendars.json"

PHONE_PATTERNS = (
    re.compile(r"(?i)\b(?:tel(?:efono|éfono)?|whatsapp|cel(?:ular)?)\b\s*[:.-]?\s*\+?\d[\d\s().-]{5,}\d"),
    re.compile(r"\+\d[\d\s().-]{6,}\d"),
    re.compile(r"\b\d{2,4}[\s.-]\d{3,4}[\s.-]\d{3,4}\b"),
)


class CalendarNotConnected(Exception):
    pass


class TokenExpired(Exception):
    pass


def redact_phones(text: str) -> tuple[str, bool]:
    cleaned = text
    removed = False
    for pattern in PHONE_PATTERNS:
        cleaned, count = pattern.subn(" ", cleaned)
        removed = removed or count > 0
    return " ".join(cleaned.split()), removed


def _parse_google_moment(value: dict | None, zone: ZoneInfo) -> datetime | date | None:
    if not value:
        return None
    if value.get("dateTime"):
        parsed = datetime.fromisoformat(value["dateTime"].replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=zone)
        return parsed.astimezone(zone)
    if value.get("date"):
        return date.fromisoformat(value["date"])
    return None


@dataclass
class SyncResult:
    connected: bool
    message: str | None
    day: date
    visits: list[Visit]
    coordination: list[CoordinationItem]
    sync_status: str = "sin_datos"
    errors: list[str] | None = None
    last_sync: datetime | None = None


class GoogleCalendarClient:
    """Lectura de Google Calendar. No crea, modifica ni elimina eventos."""

    def __init__(
        self,
        credentials_file: Path = DEFAULT_CREDENTIALS,
        token_file: Path = DEFAULT_TOKEN,
        enabled_file: Path = DEFAULT_ENABLED,
        audit_dir: Path = DEFAULT_AUDIT_DIR,
        timezone: str = "America/Argentina/Buenos_Aires",
    ) -> None:
        self.credentials_file = credentials_file
        self.token_file = token_file
        self.enabled_file = enabled_file
        self.audit_dir = audit_dir
        self.zone = ZoneInfo(timezone)

    def connected(self) -> bool:
        return self.credentials_file.is_file() and self.token_file.is_file()

    def enabled_ids(self) -> set[str]:
        if not self.enabled_file.is_file():
            return set()
        payload = json.loads(self.enabled_file.read_text(encoding="utf-8"))
        return {str(item) for item in payload.get("enabled_ids", [])}

    def list_calendars(self) -> list[dict[str, str | bool]]:
        if not self.connected():
            return []
        service = self._service()
        items = service.calendarList().list().execute().get("items", [])
        enabled = self.enabled_ids()
        calendars = [
            {
                "id": item.get("id", ""),
                "nombre": item.get("summary", ""),
                "enabled": item.get("id", "") in enabled,
            }
            for item in items
            if item.get("id")
        ]
        calendars.sort(key=lambda item: str(item["nombre"]).casefold())
        return calendars

    def sync_day(self, day: date) -> SyncResult:
        if not _SYNC_LOCK.acquire(blocking=False):
            previous = load_agenda(self.audit_dir, day)
            return self._retained(day, previous, "Ya hay una sincronización en curso.", "en_curso")
        try:
            return self._sync_day(day)
        except Exception as error:
            previous = load_agenda(self.audit_dir, day)
            return self._retained(day, previous, f"La sincronización falló: {error}", "error")
        finally:
            _SYNC_LOCK.release()

    def _sync_day(self, day: date) -> SyncResult:
        previous = load_agenda(self.audit_dir, day)
        if not self.credentials_file.is_file():
            return self._retained(day, previous, NOT_CONNECTED, "error", connected=False)
        enabled = self.enabled_ids()
        if not enabled:
            return self._retained(day, previous, "No hay calendarios habilitados para sincronizar.", "error")
        try:
            service = self._service()
        except TokenExpired as error:
            return self._retained(day, previous, f"Token vencido: {error}", "error")
        except CalendarNotConnected:
            return self._retained(day, previous, NOT_CONNECTED, "error", connected=False)
        except Exception as error:
            return self._retained(day, previous, f"Google no respondió: {error}", "error")

        errors: list[str] = []
        kept = list(previous.visits) if previous else []
        kept_coordination = list(previous.coordination) if previous else []
        seen_ids: set[str] = set()
        fresh_visits: list[Visit] = []
        fresh_coordination: list[CoordinationItem] = []
        for calendar_id in sorted(enabled):
            try:
                events = self._events_for_calendar(service, calendar_id, day)
            except Exception as error:
                errors.append(f"{calendar_id}: no se pudo leer ({error})")
                for visit in kept:
                    if str(visit.id).startswith(f"{calendar_id}|"):
                        visit.alerts.append(Alert(level="warning", message="No se pudo recuperar el evento. No se lo trata como cancelado."))
                        fresh_visits.append(visit)
                continue
            current_ids = {f"{event.calendar_id}|{event.event_id}" for event in events}
            for event in events:
                for visit, item in self._pairs(event):
                    seen_ids.add(visit.id)
                    fresh_visits.append(visit)
                    fresh_coordination.append(item)
            for visit in kept:
                if not str(visit.id).startswith(f"{calendar_id}|"):
                    continue
                if _clave_evento(visit.id) in current_ids or visit.id in seen_ids:
                    continue
                state = self._absence(service, calendar_id, _clave_evento(visit.id).split("|", 1)[1], day)
                if state == "cancelado":
                    visit.alerts.append(Alert(level="critical", message="Evento cancelado confirmado en Google Calendar."))
                    visit.status = "No lista para imprimir"
                    fresh_visits.append(visit)
                elif state == "movido":
                    errors.append(f"{visit.id}: el evento ya no corresponde a este día.")
                else:
                    errors.append(f"{visit.id}: no se pudo confirmar si fue cancelado. Se conserva.")
                    visit.alerts.append(Alert(level="warning", message="No se pudo recuperar el evento. No se lo trata como cancelado."))
                    fresh_visits.append(visit)

        if errors and not fresh_visits and kept:
            return self._retained(day, previous, "Se conserva la última agenda válida.", "conservada", errors)
        visits = fresh_visits or kept
        coordination = fresh_coordination or kept_coordination
        self._mark_duplicates(visits)
        self._mark_ambiguous(visits)
        visits.sort(
            key=lambda item: (
                item.physician.casefold(),
                item.protocol.casefold(),
                item.participant_id,
                item.jornada_id or "",
                item.jornada_orden,
                item.visit.casefold(),
            )
        )
        coordination.sort(key=lambda item: (item.physician.casefold(), item.protocol.casefold(), item.participant_id, item.visit.casefold()))
        when = datetime.now(self.zone)
        status = "conservada" if errors else "actualizada"
        agenda = DayAgenda(
            date=day,
            visits=visits,
            coordination=coordination,
            last_sync=when,
            sync_status=status,
            errors=errors,
            sync_interval_minutes=sync_interval_minutes(),
        )
        save_agenda(self.audit_dir, agenda)
        return SyncResult(True, None if not errors else "Sincronización con observaciones.", day, visits, coordination, status, errors, when)

    def reprocess_saved_day(self, day: date) -> SyncResult:
        path = self.audit_dir / f"{day.isoformat()}.jsonl"
        if not path.is_file():
            return SyncResult(True, "No hay un archivo guardado para este día.", day, [], [])
        latest: dict[tuple[str, str], dict] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            latest[(str(row.get("calendar_id") or ""), str(row.get("event_id") or ""))] = row
        visits = []
        coordination = []
        for row in latest.values():
            start = row.get("start") or f"{day.isoformat()}T00:00:00"
            event = RawCalendarEvent(
                calendar_id=str(row.get("calendar_id") or ""),
                calendar_name=str(row.get("calendar_name") or ""),
                event_id=str(row.get("event_id") or ""),
                summary=str(row.get("summary") or ""),
                description=str(row.get("description") or ""),
                start=datetime.fromisoformat(str(start).replace("Z", "+00:00")),
                end=None,
            )
            for visit, item in self._pairs(event):
                if visit.date != day:
                    continue
                visits.append(visit)
                coordination.append(item)
        visits.sort(
            key=lambda item: (
                item.physician.casefold(),
                item.protocol.casefold(),
                item.participant_id,
                item.jornada_id or "",
                item.jornada_orden,
                item.visit.casefold(),
            )
        )
        coordination.sort(key=lambda item: (item.physician.casefold(), item.protocol.casefold(), item.participant_id, item.visit.casefold()))
        return SyncResult(True, None, day, visits, coordination)

    def _events_for_calendar(self, service, calendar_id: str, day: date) -> list[RawCalendarEvent]:
        start = datetime.combine(day, time.min, self.zone)
        end = start + timedelta(days=1)
        items = []
        page = None
        while True:
            response = (
                service.events()
                .list(
                    calendarId=calendar_id,
                    timeMin=start.isoformat(),
                    timeMax=end.isoformat(),
                    singleEvents=True,
                    showDeleted=False,
                    maxResults=250,
                    **({"pageToken": page} if page else {}),
                )
                .execute()
            )
            items.extend(response.get("items", []))
            page = response.get("nextPageToken")
            if not page:
                break
        calendar_name = self._calendar_name(service, calendar_id)
        events: list[RawCalendarEvent] = []
        revisions: dict[str, str] = {}
        for item in items:
            if item.get("status") == "cancelled":
                continue
            start_value = _parse_google_moment(item.get("start"), self.zone)
            if start_value is None:
                continue
            event_id = str(item.get("id", ""))
            revisions[event_id] = known_revision(self.audit_dir, calendar_id, event_id)
            event = RawCalendarEvent(
                calendar_id=calendar_id,
                calendar_name=calendar_name,
                event_id=event_id,
                summary=str(item.get("summary", "")),
                description=str(item.get("description", "") or ""),
                start=start_value,
                end=_parse_google_moment(item.get("end"), self.zone),
                updated=str(item.get("updated", "")),
            )
            events.append(event)
        commit_audit_batch(self.audit_dir, events)
        for event in events:
            previous = revisions.get(event.event_id, "")
            if previous and event.updated and previous != event.updated:
                object.__setattr__(event, "_modified", True)
        visible = []
        for event in events:
            logistics = extract_logistics(event.summary, event.description)
            cleaned = self._without_phones(event)
            object.__setattr__(cleaned, "_logistics", logistics)
            visible.append(cleaned)
        return visible

    def _without_phones(self, event: RawCalendarEvent) -> RawCalendarEvent:
        summary, summary_hit = redact_phones(event.summary)
        description, description_hit = redact_phones(event.description)
        cleaned = event.model_copy(
            update={
                "summary": summary,
                "description": description,
                "event_id": event.event_id,
            }
        )
        object.__setattr__(cleaned, "_phones_removed", summary_hit or description_hit)
        return cleaned

    def _to_visit(
        self,
        event: RawCalendarEvent,
        visita: str | None = None,
        sufijo: str = "",
        *,
        motivo: str | None = None,
        jornada_id: str = "",
        jornada_orden: int = 0,
        referencia: str | None = None,
    ) -> Visit:
        normalized = normalize_event(
            event,
            visita,
            motivo=motivo,
            jornada_id=jornada_id,
            jornada_orden=jornada_orden,
            referencia=referencia,
        )
        alerts = [Alert(level="critical" if "prioritaria" in message or message.startswith("Calendar menciona REMIS") or message.startswith("Calendar menciona RECONSENTIR") else "warning", message=message) for message in normalized.alertas]
        if getattr(event, "_phones_removed", False):
            alerts.append(Alert(level="warning", message="Se eliminó un teléfono del contenido de Calendar."))
        if getattr(event, "_modified", False):
            alerts.append(Alert(level="info", message="Evento modificado desde la sincronización anterior."))
        modality = normalized.modalidad_operativa if normalized.modalidad_operativa in {"Presencial", "Telefónica", "No definida"} else "No definida"
        printable = normalized.lista_para_imprimir and normalized.identificador_confirmado and bool(normalized.visita) and normalized.matriz_vinculada
        return Visit(
            id=f"{event.calendar_id}|{event.event_id}{sufijo}",
            date=normalized.fecha,
            protocol=normalized.protocolo,
            participant_id=normalized.participante_id,
            participant_name=normalized.nombre,
            visit=normalized.visita or "No identificada",
            physician=normalized.medico,
            modality=modality,
            status="No lista para imprimir" if not printable else "Lista para imprimir",
            window_status="No calculada por Calendar",
            calendar_source=event.calendar_name,
            procedures=[],
            alerts=alerts,
            identifier_status=normalized.identificador_estado,
            operational_modality=normalized.modalidad_operativa,
            protocol_modality=normalized.modalidad_protocolar,
            matrix_linked=normalized.matriz_vinculada,
            printable=False,
            operational_type=normalized.tipo_operativo,
            calendar_indications=calendar_indications(event.summary, event.description),
            visit_motivo=normalized.motivo_cita,
            calendar_reference=normalized.referencia_calendario,
            jornada_id=normalized.jornada_id,
            jornada_orden=normalized.jornada_orden,
        )

    def _calendar_name(self, service, calendar_id: str) -> str:
        try:
            payload = service.calendars().get(calendarId=calendar_id).execute()
        except Exception:
            return calendar_id
        return str(payload.get("summary") or calendar_id)

    def _pairs(self, event: RawCalendarEvent) -> list[tuple[Visit, CoordinationItem]]:
        from .normalizer import planificar_jornada_maritime2, planificar_visitas

        jornada = planificar_jornada_maritime2(event.summary, event.description, event.calendar_name)
        if jornada:
            base = f"{event.calendar_id}|{event.event_id}"
            pares = []
            for item in jornada:
                visit, coord = self._pair(
                    event,
                    item["visita"],
                    item["sufijo"],
                    motivo=item.get("motivo") or "",
                    jornada_id=base,
                    jornada_orden=int(item.get("orden") or 0),
                    referencia=item.get("referencia") or base,
                )
                # ID del estudio principal queda en el cierre; extensión arranca pendiente.
                if int(item.get("orden") or 0) == 1 or "extensi" in (item.get("visita") or "").casefold():
                    visit.participant_id = ""
                    visit.identifier_status = "pendiente_extension"
                    coord.participant_id = ""
                pares.append((visit, coord))
            return pares

        etiquetas, nota = planificar_visitas(event.summary, event.description)
        if len(etiquetas) <= 1:
            visit, item = self._pair(event)
            if nota:
                visit.alerts.append(Alert(level="warning", message=nota))
            return [(visit, item)]
        return [self._pair(event, etiqueta, "" if orden == 0 else f"#{etiqueta}") for orden, etiqueta in enumerate(etiquetas)]

    def _pair(
        self,
        event: RawCalendarEvent,
        visita: str | None = None,
        sufijo: str = "",
        *,
        motivo: str | None = None,
        jornada_id: str = "",
        jornada_orden: int = 0,
        referencia: str | None = None,
    ) -> tuple[Visit, CoordinationItem]:
        logistics = getattr(event, "_logistics", None) or extract_logistics(event.summary, event.description)
        visit = self._to_visit(
            event,
            visita,
            sufijo,
            motivo=motivo,
            jornada_id=jornada_id,
            jornada_orden=jornada_orden,
            referencia=referencia,
        )
        item = CoordinationItem(
            participant_id=visit.participant_id,
            participant_name=visit.participant_name,
            protocol=visit.protocol,
            visit=visit.visit,
            phone=logistics["telefono"],
            address=logistics["domicilio"],
            remis=logistics["remis"],
            operational_modality=visit.operational_modality,
            physician=visit.physician,
            logistics_notes=logistics["observaciones_logisticas"],
            contact_status="No informado",
        )
        return visit, item

    def _absence(self, service, calendar_id: str, event_id: str, day: date) -> str:
        try:
            payload = service.events().get(calendarId=calendar_id, eventId=event_id).execute()
        except Exception as error:
            status = getattr(getattr(error, "resp", None), "status", None)
            if status in {404, 410}:
                return "cancelado"
            return "no_recuperado"
        if payload.get("status") == "cancelled":
            return "cancelado"
        start = _parse_google_moment(payload.get("start"), self.zone)
        if start is not None and event_date_name(start) != day.isoformat():
            return "movido"
        return "no_recuperado"

    def _mark_duplicates(self, visits: list[Visit]) -> None:
        groups: dict[tuple[str, str, str], list[Visit]] = {}
        for visit in visits:
            if not visit.participant_id:
                continue
            groups.setdefault((visit.protocol.casefold(), visit.participant_id.casefold(), visit.visit.casefold()), []).append(visit)
        for grouped in groups.values():
            sources = {item.id.split("|", 1)[0] for item in grouped}
            if len(grouped) > 1 and len(sources) > 1:
                for visit in grouped:
                    visit.alerts.append(Alert(level="warning", message="Posible duplicado entre calendarios."))

    def _mark_ambiguous(self, visits: list[Visit]) -> None:
        for visit in visits:
            if visit.identifier_status.startswith("candidato"):
                visit.alerts.append(Alert(level="warning", message="Identificador ambiguo: no está confirmado contra Screening."))

    def _retained(self, day: date, previous: DayAgenda | None, message: str, status: str, errors: list[str] | None = None, connected: bool = True) -> SyncResult:
        notes = list(errors or [])
        if message:
            notes = [message, *notes]
        if previous is None:
            return SyncResult(connected, message, day, [], [], status, notes, None)
        return SyncResult(connected, message, day, previous.visits, previous.coordination, status, notes, previous.last_sync)

    def _service(self, allow_interactive: bool = False):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        if not self.credentials_file.is_file():
            raise CalendarNotConnected(NOT_CONNECTED)

        credentials = None
        if self.token_file.is_file():
            credentials = Credentials.from_authorized_user_file(str(self.token_file), SCOPES)
        if credentials and credentials.valid and READONLY_SCOPE in set(credentials.scopes or SCOPES):
            return build("calendar", "v3", credentials=credentials, cache_discovery=False)
        if credentials and credentials.expired and credentials.refresh_token:
            try:
                credentials.refresh(Request())
            except Exception as error:
                raise TokenExpired(str(error)) from error
        elif not (credentials and credentials.valid):
            if not allow_interactive:
                raise TokenExpired("el token no admite renovación automática")
            from google_auth_oauthlib.flow import InstalledAppFlow

            flow = InstalledAppFlow.from_client_secrets_file(str(self.credentials_file), SCOPES)
            credentials = flow.run_local_server(port=0, open_browser=True)
        else:
            raise TokenExpired("el token no es válido")
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        self.token_file.write_text(credentials.to_json(), encoding="utf-8")
        return build("calendar", "v3", credentials=credentials, cache_discovery=False)


def event_date_name(value: datetime | date) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    return value.isoformat()


def _clave_evento(visit_id: str) -> str:
    return str(visit_id).split("#", 1)[0]


def sync_interval_minutes() -> int:
    try:
        return max(1, int(os.getenv("AGENDA_SYNC_MINUTES", "15")))
    except ValueError:
        return 15


def default_client() -> GoogleCalendarClient:
    return GoogleCalendarClient(timezone=os.getenv("CALENDAR_TIMEZONE", "America/Argentina/Buenos_Aires"))
