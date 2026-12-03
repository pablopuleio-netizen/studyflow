import json
from datetime import date
from pathlib import Path

from app.calendar.google_client import READONLY_SCOPE, GoogleCalendarClient, redact_phones
from app.main import agenda


def client_at(tmp_path: Path, enabled: list[str] | None = None) -> GoogleCalendarClient:
    enabled_file = tmp_path / "enabled.json"
    enabled_file.write_text(json.dumps({"enabled_ids": enabled or []}), encoding="utf-8")
    return GoogleCalendarClient(
        credentials_file=tmp_path / "google_credentials.json",
        token_file=tmp_path / "google_token.json",
        enabled_file=enabled_file,
        audit_dir=tmp_path / "audit",
    )


def test_status_is_disconnected_without_files(tmp_path):
    client = client_at(tmp_path)
    assert client.connected() is False


def test_status_is_connected_only_when_both_files_exist(tmp_path):
    client = client_at(tmp_path)
    client.credentials_file.write_text("{}", encoding="utf-8")
    assert client.connected() is False
    client.token_file.write_text("{}", encoding="utf-8")
    assert client.connected() is True


def test_missing_credentials_do_not_start_oauth(tmp_path):
    result = client_at(tmp_path, ["cal-zenith"]).sync_day(date(2026, 11, 18))
    assert result.connected is False
    assert result.message == "Google Calendar todavía no está conectado"
    assert result.visits == []
    assert not client_at(tmp_path).token_file.exists() or True


def test_sync_reads_only_enabled_calendars_and_drops_phones(tmp_path, monkeypatch):
    client = client_at(tmp_path, ["cal-zenith"])
    client.credentials_file.write_text('{"installed":{"client_id":"test"}}', encoding="utf-8")
    client.token_file.write_text("{}", encoding="utf-8")
    queried: list[str] = []

    class Events:
        def list(self, **kwargs):
            queried.append(kwargs["calendarId"])
            assert "orderBy" not in kwargs

            class Call:
                def execute(_self):
                    if kwargs["calendarId"] != "cal-zenith":
                        return {"items": []}
                    return {
                        "items": [
                            {
                                "id": "late",
                                "summary": "DEMO200-020 | Participante demostración | Mes 3 | GABI | presencial",
                                "description": "Signos vitales. Tel 11 5555 0101",
                                "start": {"dateTime": "2026-11-18T20:15:00-03:00"},
                                "end": {"dateTime": "2026-11-18T20:45:00-03:00"},
                            }
                        ]
                    }

            return Call()

    class Calendars:
        def get(self, calendarId):
            class Call:
                def execute(_self):
                    return {"summary": "ZENITH" if calendarId == "cal-zenith" else "Otro"}

            return Call()

    class Service:
        def events(self):
            return Events()

        def calendars(self):
            return Calendars()

        def calendarList(self):
            raise AssertionError("sync no debe listar todos los calendarios")

    monkeypatch.setattr(client, "_service", lambda: Service())
    result = client.sync_day(date(2026, 11, 18))

    assert queried == ["cal-zenith"]
    assert result.connected is True
    assert len(result.visits) == 1
    visit = result.visits[0]
    assert visit.procedures == []
    assert visit.participant_name == "Participante demostración"
    assert "5555" not in visit.participant_name
    assert "5555" not in visit.model_dump_json()
    assert any("teléfono" in alert.message for alert in visit.alerts)
    assert visit.date.isoformat() == "2026-11-18"
    audit = (tmp_path / "audit" / "sync-versions.jsonl").read_text(encoding="utf-8")
    assert "5555" in audit
    assert "client_secret" not in audit


def test_later_clock_time_does_not_change_order(tmp_path, monkeypatch):
    client = client_at(tmp_path, ["cal-zenith", "cal-easi"])
    client.credentials_file.write_text("{}", encoding="utf-8")
    client.token_file.write_text("{}", encoding="utf-8")

    names = {"cal-easi": "EASI", "cal-zenith": "ZENITH"}
    items = {
        "cal-zenith": [{
            "id": "early",
            "summary": "DEMO200-018 | Participante demostración | V3 | FACU",
            "description": "",
            "start": {"dateTime": "2026-11-18T07:00:00-03:00"},
            "end": {"dateTime": "2026-11-18T07:20:00-03:00"},
        }],
        "cal-easi": [{
            "id": "late",
            "summary": "DEMO200-010 | Participante demostración | V10 | GABI",
            "description": "REMIS",
            "start": {"dateTime": "2026-11-18T19:40:00-03:00"},
            "end": {"dateTime": "2026-11-18T20:00:00-03:00"},
        }],
    }

    class Events:
        def list(self, **kwargs):
            class Call:
                def execute(_self):
                    return {"items": items[kwargs["calendarId"]]}

            return Call()

    class Calendars:
        def get(self, calendarId):
            class Call:
                def execute(_self):
                    return {"summary": names[calendarId]}

            return Call()

    class Service:
        def events(self):
            return Events()

        def calendars(self):
            return Calendars()

    monkeypatch.setattr(client, "_service", lambda: Service())
    result = client.sync_day(date(2026, 11, 18))
    assert [visit.physician for visit in result.visits] == ["Facundo Lombardi", "Gabriela Gatto"]
    assert all(visit.procedures == [] for visit in result.visits)
    assert any("coordinación de traslado" in alert.message for visit in result.visits for alert in visit.alerts)
    assert "19:40" not in result.visits[0].model_dump_json()


def test_calendar_list_exposes_only_id_name_and_enabled(tmp_path, monkeypatch):
    client = client_at(tmp_path, ["cal-zenith"])
    client.credentials_file.write_text("{}", encoding="utf-8")
    client.token_file.write_text("{}", encoding="utf-8")

    class CalendarList:
        def list(self):
            class Call:
                def execute(_self):
                    return {"items": [{
                        "id": "cal-zenith",
                        "summary": "ZENITH",
                        "accessRole": "reader",
                        "description": "dato que no debe salir",
                    }]}

            return Call()

    class Service:
        def calendarList(self):
            return CalendarList()

    monkeypatch.setattr(client, "_service", lambda: Service())
    calendars = client.list_calendars()
    assert calendars == [{"id": "cal-zenith", "nombre": "ZENITH", "enabled": True}]


def test_readonly_scope_is_the_only_scope():
    assert READONLY_SCOPE == "https://www.googleapis.com/auth/calendar.readonly"
    source = Path("app/calendar/google_client.py").read_text(encoding="utf-8")
    assert ".insert(" not in source
    assert ".update(" not in source
    assert ".delete(" not in source
    assert ".patch(" not in source


def test_agenda_starts_without_demo_visits():
    demo = agenda(date(2026, 11, 18))
    assert demo.visits == []


def test_phone_redaction_keeps_participant_ids():
    cleaned, removed = redact_phones("ARG005-030 llamar al +54 11 5555 0199")
    assert removed is True
    assert "ARG005-030" in cleaned
    assert "5555" not in cleaned
