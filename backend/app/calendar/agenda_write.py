"""Agendar / reprogramar: escribe en Calendar y actualiza solo esa cita en la agenda local."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from ..models import CoordinationItem, DayAgenda, Visit
from .agenda_store import load_agenda, save_agenda
from .google_client import GoogleCalendarClient, default_client
from .registry import resolve_study
from .write_client import (
    SIN_ESCRITURA_CONECTADA,
    CalendarWriteClient,
    CalendarWriteDenied,
    default_write_client,
    parse_cita_id,
)


def _ahora(zone: ZoneInfo) -> datetime:
    return datetime.now(zone)


def _ordenar(visits: list[Visit], coordination: list[CoordinationItem]) -> None:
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
    coordination.sort(
        key=lambda item: (
            item.physician.casefold(),
            item.protocol.casefold(),
            item.participant_id,
            item.visit.casefold(),
        )
    )


def _agenda_vacia(day: date, client: GoogleCalendarClient) -> DayAgenda:
    return DayAgenda(date=day, visits=[], coordination=[], sync_status="actualizada", last_sync=_ahora(client.zone))


def _cargar(client: GoogleCalendarClient, day: date) -> DayAgenda:
    return load_agenda(client.audit_dir, day) or _agenda_vacia(day, client)


def _quitar_evento(agenda: DayAgenda, calendar_id: str, event_id: str) -> None:
    clave = f"{calendar_id}|{event_id}"
    visitas = [v for v in agenda.visits if not str(v.id).startswith(clave)]
    pares = {(v.participant_id, v.visit) for v in visitas}
    agenda.visits = visitas
    agenda.coordination = [item for item in agenda.coordination if (item.participant_id, item.visit) in pares]


def _incorporar(agenda: DayAgenda, visits: list[Visit], coordination: list[CoordinationItem]) -> None:
    existentes = {v.id: i for i, v in enumerate(agenda.visits)}
    for visit in visits:
        if visit.id in existentes:
            agenda.visits[existentes[visit.id]] = visit
        else:
            agenda.visits.append(visit)
    coord_idx = {(c.participant_id, c.visit): i for i, c in enumerate(agenda.coordination)}
    for item in coordination:
        clave = (item.participant_id, item.visit)
        if clave in coord_idx:
            agenda.coordination[coord_idx[clave]] = item
        else:
            agenda.coordination.append(item)
    _ordenar(agenda.visits, agenda.coordination)


def _nombre_calendario(client: GoogleCalendarClient, calendar_id: str) -> str:
    try:
        if client.connected():
            return client._calendar_name(client._service(), calendar_id)
    except Exception:
        pass
    return resolve_study(calendar_id, "").estudio or calendar_id


def refrescar_evento_en_agenda(
    client: GoogleCalendarClient,
    writer: CalendarWriteClient,
    calendar_id: str,
    event_payload: dict,
    fecha_anterior: date | None = None,
) -> list[Visit]:
    """Relee el evento confirmado por Google y actualiza solo esas citas en la agenda."""
    calendar_name = _nombre_calendario(client, calendar_id)
    raw = writer.evento_a_raw(calendar_id, calendar_name, event_payload)
    pares = client._pairs(raw)
    visits = [visit for visit, _item in pares]
    coordination = [item for _visit, item in pares]
    if not visits:
        return []
    dia_nuevo = visits[0].date
    event_id = str(event_payload.get("id") or raw.event_id)

    if fecha_anterior and fecha_anterior != dia_nuevo:
        vieja = _cargar(client, fecha_anterior)
        _quitar_evento(vieja, calendar_id, event_id)
        vieja.last_sync = _ahora(client.zone)
        vieja.sync_status = "actualizada"
        save_agenda(client.audit_dir, vieja)

    nueva = _cargar(client, dia_nuevo)
    _quitar_evento(nueva, calendar_id, event_id)
    _incorporar(nueva, visits, coordination)
    nueva.last_sync = _ahora(client.zone)
    nueva.sync_status = "actualizada"
    save_agenda(client.audit_dir, nueva)
    return visits


def construir_summary(*, protocolo: str, participante_id: str, nombre: str, visita: str, medico: str) -> str:
    partes = [protocolo.strip(), participante_id.strip(), nombre.strip(), visita.strip(), medico.strip()]
    return " ".join(part for part in partes if part)


def _buscar_fecha_cita(reader: GoogleCalendarClient, calendar_id: str, event_id: str, alrededor: date) -> date | None:
    clave = f"{calendar_id}|{event_id}"
    for offset in range(-45, 46):
        candidato = alrededor + timedelta(days=offset)
        agenda = load_agenda(reader.audit_dir, candidato)
        if agenda and any(str(v.id).startswith(clave) for v in agenda.visits):
            return candidato
    return None


def agendar_cita(
    *,
    protocolo: str,
    participante_id: str,
    nombre: str,
    visita: str,
    medico: str,
    day: date,
    hora_inicio: str,
    hora_fin: str | None = None,
    description: str = "",
    calendar_id: str | None = None,
    usuario_id: int | None = None,
    writer: CalendarWriteClient | None = None,
    reader: GoogleCalendarClient | None = None,
) -> dict:
    writer = writer or default_write_client(usuario_id)
    reader = reader or default_client()
    if not writer.connected():
        raise CalendarWriteDenied(SIN_ESCRITURA_CONECTADA)
    cal_id = (calendar_id or writer.calendar_id_para_protocolo(protocolo) or "").strip()
    if not cal_id:
        raise ValueError("no hay un calendario de StudyFlow para ese protocolo")
    summary = construir_summary(
        protocolo=protocolo,
        participante_id=participante_id,
        nombre=nombre,
        visita=visita,
        medico=medico,
    )
    created = writer.crear_evento(
        calendar_id=cal_id,
        summary=summary,
        description=description,
        day=day,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
    )
    visits = refrescar_evento_en_agenda(reader, writer, cal_id, created)
    return {
        "ok": True,
        "calendar_id": cal_id,
        "event_id": created.get("id"),
        "fecha": day.isoformat(),
        "visitas": [v.model_dump(mode="json") for v in visits],
        "mensaje": "Cita agendada en Calendar.",
    }


def reprogramar_cita(
    *,
    cita_id: str,
    day: date,
    hora_inicio: str,
    hora_fin: str | None = None,
    summary: str | None = None,
    description: str | None = None,
    usuario_id: int | None = None,
    writer: CalendarWriteClient | None = None,
    reader: GoogleCalendarClient | None = None,
) -> dict:
    """Actualiza el mismo evento de Google. Conserva calendar_id|event_id[#sufijo] → vínculo clínico intacto."""
    writer = writer or default_write_client(usuario_id)
    reader = reader or default_client()
    if not writer.connected():
        raise CalendarWriteDenied(SIN_ESCRITURA_CONECTADA)
    calendar_id, event_id, _sufijo = parse_cita_id(cita_id)
    fecha_anterior = _buscar_fecha_cita(reader, calendar_id, event_id, day)
    updated = writer.actualizar_evento(
        calendar_id=calendar_id,
        event_id=event_id,
        day=day,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        summary=summary,
        description=description,
    )
    visits = refrescar_evento_en_agenda(reader, writer, calendar_id, updated, fecha_anterior=fecha_anterior)
    return {
        "ok": True,
        "calendar_id": calendar_id,
        "event_id": event_id,
        "cita_id": cita_id,
        "fecha": day.isoformat(),
        "fecha_anterior": fecha_anterior.isoformat() if fecha_anterior else None,
        "visitas": [v.model_dump(mode="json") for v in visits],
        "ids": [v.id for v in visits],
        "mensaje": "Cita reprogramada en Calendar. Se conserva el vínculo con horarios, pasos y notas.",
    }
