import json
from datetime import date

from app.calendar.agenda_store import load_agenda, save_agenda
from app.calendar.google_client import GoogleCalendarClient, TokenExpired, _SYNC_LOCK
from app.models import DayAgenda, Visit
from tests.test_google_calendar import client_at


DAY = date(2026, 11, 20)


def _service(pages):
    class Events:
        def list(self, **kwargs):
            class Call:
                def execute(_self):
                    token = kwargs.get("pageToken")
                    page = pages.get(token or "", {"items": []})
                    return page
            return Call()

        def get(self, **kwargs):
            class Call:
                def execute(_self):
                    found = pages.get("get", {}).get(kwargs["eventId"])
                    if found is None:
                        error = ConnectionError("sin red")
                        raise error
                    return found
            return Call()

    class Calendars:
        def get(self, calendarId):
            class Call:
                def execute(_self):
                    return {"summary": "ZENITH"}
            return Call()

    class Service:
        def events(self):
            return Events()

        def calendars(self):
            return Calendars()

    return Service()


def _ready(client: GoogleCalendarClient):
    client.credentials_file.write_text("{}", encoding="utf-8")
    client.token_file.write_text("{}", encoding="utf-8")


def test_paginacion_reune_las_dos_paginas(tmp_path, monkeypatch):
    client = client_at(tmp_path, ["cal-a"])
    _ready(client)
    pages = {
        "": {"items": [{"id": "uno", "summary": "DEMO100 | Ana | V1 | GABI | presencial", "start": {"date": "2026-11-20"}, "updated": "t1"}], "nextPageToken": "p2"},
        "p2": {"items": [{"id": "dos", "summary": "DEMO200 | Luis | V2 | GABI | presencial", "start": {"date": "2026-11-20"}, "updated": "t1"}]},
    }
    monkeypatch.setattr(client, "_service", lambda: _service(pages))
    result = client.sync_day(DAY)
    assert {visit.id for visit in result.visits} == {"cal-a|uno", "cal-a|dos"}
    assert load_agenda(client.audit_dir, DAY) is not None


def test_evento_modificado_cancelado_y_duplicado(tmp_path, monkeypatch):
    client = client_at(tmp_path, ["cal-a", "cal-b"])
    _ready(client)
    first = {
        "": {"items": [{"id": "mismo", "summary": "DEMO300-030 | Ana | V1 | GABI | presencial", "start": {"date": "2026-11-20"}, "updated": "t1"}]},
        "get": {},
    }
    monkeypatch.setattr(client, "_service", lambda: _service(first))
    client.sync_day(DAY)
    second = {
        "": {"items": [
            {"id": "mismo", "summary": "DEMO300-030 | Ana | V1 | GABI | presencial", "start": {"date": "2026-11-20"}, "updated": "t2"},
            {"id": "otro", "summary": "DEMO300-030 | Ana | V1 | GABI | presencial", "start": {"date": "2026-11-20"}, "updated": "t1"},
        ]},
        "get": {"viejo": {"status": "cancelled"}},
    }
    saved = load_agenda(client.audit_dir, DAY)
    saved.visits.append(Visit(
        id="cal-a|viejo", date=DAY, protocol="cal-a", participant_id="DEMO1", participant_name="Ana",
        visit="V1", physician="GABI", modality="Presencial", status="No lista para imprimir",
        window_status="", calendar_source="cal-a", procedures=[],
    ))
    save_agenda(client.audit_dir, saved)
    monkeypatch.setattr(client, "_service", lambda: _service(second))
    result = client.sync_day(DAY)
    texts = " ".join(alert.message for visit in result.visits for alert in visit.alerts)
    assert "modificado" in texts
    assert "cancelado confirmado" in texts
    assert "duplicado" in texts


def test_google_caido_conserva_la_agenda(tmp_path, monkeypatch):
    client = client_at(tmp_path, ["cal-a"])
    _ready(client)
    save_agenda(client.audit_dir, DayAgenda(date=DAY, visits=[Visit(
        id="cal-a|uno", date=DAY, protocol="ZENITH", participant_id="DEMO1", participant_name="Ana",
        visit="V1", physician="GABI", modality="Presencial", status="No lista para imprimir",
        window_status="", calendar_source="cal-a", procedures=[],
    )], sync_status="actualizada"))
    monkeypatch.setattr(client, "_service", lambda: (_ for _ in ()).throw(TokenExpired("vencido")))
    result = client.sync_day(DAY)
    assert result.sync_status == "error"
    assert result.visits[0].id == "cal-a|uno"
    other = GoogleCalendarClient(client.credentials_file, client.token_file, client.enabled_file, client.audit_dir)
    assert load_agenda(other.audit_dir, DAY).visits[0].id == "cal-a|uno"


def test_dos_sincronizaciones_no_corren_juntas(tmp_path):
    client = client_at(tmp_path, ["cal-a"])
    _ready(client)
    _SYNC_LOCK.acquire()
    try:
        result = client.sync_day(DAY)
    finally:
        _SYNC_LOCK.release()
    assert result.sync_status == "en_curso"
    assert "en curso" in (result.message or "")


def test_identificador_ambiguo(tmp_path, monkeypatch):
    client = client_at(tmp_path, ["cal-a"])
    _ready(client)
    pages = {"": {"items": [{"id": "uno", "summary": "123456 GABI presencial", "start": {"date": "2026-11-20"}, "updated": "t1"}]}}
    monkeypatch.setattr(client, "_service", lambda: _service(pages))
    result = client.sync_day(DAY)
    assert any("ambiguo" in alert.message for alert in result.visits[0].alerts)
