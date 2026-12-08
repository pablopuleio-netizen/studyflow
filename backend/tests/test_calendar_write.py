"""Agendar / Reprogramar: escritura en Calendar con ACL y vínculo clínico estable."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.calendar.agenda_store import load_agenda, save_agenda
from app.calendar.agenda_write import agendar_cita, construir_summary, reprogramar_cita, refrescar_evento_en_agenda
from app.calendar.google_client import GoogleCalendarClient
from app.calendar.write_client import (
    SIN_PERMISO_EDICION,
    WRITE_SCOPE,
    CalendarWriteClient,
    CalendarWriteDenied,
    parse_cita_id,
)
from app.models import DayAgenda, Visit


ZONE = ZoneInfo("America/Argentina/Buenos_Aires")


class FakeHttpError(Exception):
    def __init__(self, status: int):
        self.resp = type("R", (), {"status": status})()


def test_readonly_client_sigue_sin_escritura():
    source = Path("app/calendar/google_client.py").read_text(encoding="utf-8")
    assert ".insert(" not in source
    assert ".update(" not in source
    assert ".delete(" not in source
    assert ".patch(" not in source
    write_source = Path("app/calendar/write_client.py").read_text(encoding="utf-8")
    assert WRITE_SCOPE == "https://www.googleapis.com/auth/calendar.events"
    assert ".insert(" in write_source
    assert ".patch(" in write_source


def test_parse_cita_id_conserva_evento_base():
    cal, evt, sufijo = parse_cita_id("cal-test|evt-123#W72-cierre")
    assert cal == "cal-test"
    assert evt == "evt-123"
    assert sufijo == "#W72-cierre"


def test_sc_con_lectura_recibe_mensaje_claro(tmp_path):
    writer = CalendarWriteClient(
        credentials_file=tmp_path / "creds.json",
        token_file=tmp_path / "write_token.json",
    )
    writer.credentials_file.write_text("{}", encoding="utf-8")
    writer.token_file.write_text("{}", encoding="utf-8")

    class Service:
        def calendarList(self):
            class Call:
                def get(self, calendarId):
                    class Exec:
                        def execute(self_inner):
                            return {"id": calendarId, "accessRole": "reader"}

                    return Exec()

            return Call()

    writer._service = lambda allow_interactive=False: Service()  # type: ignore[method-assign]
    with pytest.raises(CalendarWriteDenied) as exc:
        writer.exigir_edicion("cal-prueba")
    assert "lectura" in str(exc.value).casefold()
    assert str(exc.value) == SIN_PERMISO_EDICION


def test_sc_con_edicion_puede_guardar(tmp_path):
    writer = CalendarWriteClient(credentials_file=tmp_path / "c.json", token_file=tmp_path / "t.json")
    writer.credentials_file.write_text("{}", encoding="utf-8")
    writer.token_file.write_text("{}", encoding="utf-8")
    creado = {
        "id": "evt-nuevo",
        "summary": "CHAGAS DEMO100-001 Participante V2 GABI",
        "description": "",
        "start": {"dateTime": "2026-12-20T09:00:00-03:00"},
        "end": {"dateTime": "2026-12-20T09:30:00-03:00"},
    }

    class Service:
        def calendarList(self):
            class Call:
                def get(self, calendarId):
                    class Exec:
                        def execute(self_inner):
                            return {"id": calendarId, "accessRole": "writer"}

                    return Exec()

            return Call()

        def events(self):
            class Events:
                def insert(self, calendarId, body):
                    class Exec:
                        def execute(self_inner):
                            assert calendarId == "cal-prueba"
                            assert "DEMO100-001" in body["summary"]
                            return creado

                    return Exec()

            return Events()

    writer._service = lambda allow_interactive=False: Service()  # type: ignore[method-assign]
    reader = GoogleCalendarClient(audit_dir=tmp_path / "audit")
    (tmp_path / "audit" / "agenda").mkdir(parents=True)
    resultado = agendar_cita(
        protocolo="CHAGAS",
        participante_id="DEMO100-001",
        nombre="Participante",
        visita="V2",
        medico="Gabriela Gatto",
        day=date(2026, 12, 20),
        hora_inicio="09:00",
        calendar_id="cal-prueba",
        writer=writer,
        reader=reader,
    )
    assert resultado["ok"] is True
    assert resultado["event_id"] == "evt-nuevo"
    agenda = load_agenda(reader.audit_dir, date(2026, 12, 20))
    assert agenda is not None
    assert any(v.id.startswith("cal-prueba|evt-nuevo") for v in agenda.visits)


def test_reprogramar_conserva_mismo_event_id_y_cita(tmp_path):
    audit = tmp_path / "audit"
    (audit / "agenda").mkdir(parents=True)
    reader = GoogleCalendarClient(audit_dir=audit)
    cita_id = "cal-prueba|evt-fijo"
    visita = Visit(
        id=cita_id,
        date=date(2026, 12, 18),
        protocol="CHAGAS",
        participant_id="DEMO100-002",
        participant_name="Participante",
        visit="V3",
        physician="Gabriela Gatto",
        modality="No definida",
        status="No lista para imprimir",
        window_status="",
        calendar_source="CHAGAS",
        procedures=[],
    )
    save_agenda(
        audit,
        DayAgenda(date=date(2026, 12, 18), visits=[visita], coordination=[], sync_status="actualizada"),
    )
    writer = CalendarWriteClient(credentials_file=tmp_path / "c.json", token_file=tmp_path / "t.json")
    writer.credentials_file.write_text("{}", encoding="utf-8")
    writer.token_file.write_text("{}", encoding="utf-8")
    actualizado = {
        "id": "evt-fijo",
        "summary": "CHAGAS DEMO100-002 Participante V3 GABI",
        "description": "",
        "start": {"dateTime": "2026-12-21T11:00:00-03:00"},
        "end": {"dateTime": "2026-12-21T11:30:00-03:00"},
    }

    class Service:
        def calendarList(self):
            class Call:
                def get(self, calendarId):
                    class Exec:
                        def execute(self_inner):
                            return {"accessRole": "owner"}

                    return Exec()

            return Call()

        def events(self):
            class Events:
                def get(self, calendarId, eventId):
                    class Exec:
                        def execute(self_inner):
                            return {
                                "id": eventId,
                                "summary": "CHAGAS DEMO100-002 Participante V3 GABI",
                                "start": {"dateTime": "2026-12-18T09:00:00-03:00"},
                                "end": {"dateTime": "2026-12-18T09:30:00-03:00"},
                            }

                    return Exec()

                def patch(self, calendarId, eventId, body):
                    class Exec:
                        def execute(self_inner):
                            assert eventId == "evt-fijo"
                            assert "2026-12-21" in body["start"]["dateTime"]
                            return actualizado

                    return Exec()

            return Events()

    writer._service = lambda allow_interactive=False: Service()  # type: ignore[method-assign]
    resultado = reprogramar_cita(
        cita_id=cita_id,
        day=date(2026, 12, 21),
        hora_inicio="11:00",
        writer=writer,
        reader=reader,
    )
    assert resultado["event_id"] == "evt-fijo"
    assert cita_id in resultado["ids"]
    vieja = load_agenda(audit, date(2026, 12, 18))
    nueva = load_agenda(audit, date(2026, 12, 21))
    assert vieja is not None and all(v.id != cita_id for v in vieja.visits)
    assert nueva is not None and any(v.id == cita_id for v in nueva.visits)


def test_summary_agendar():
    assert "V2" in construir_summary(
        protocolo="CHAGAS",
        participante_id="DEMO100-001",
        nombre="Participante",
        visita="V2",
        medico="GABI",
    )


def test_token_escritura_es_por_usuario(tmp_path):
    from app.calendar.write_client import token_path_para_usuario

    a = token_path_para_usuario(11, tmp_path)
    b = token_path_para_usuario(22, tmp_path)
    assert a != b
    assert a.name == "11.json"
    assert b.name == "22.json"


def _fake_service(access_role: str, created_id: str = "evt-x"):
    class Service:
        def calendarList(self):
            class Call:
                def get(self, calendarId):
                    class Exec:
                        def execute(self_inner):
                            return {"id": calendarId, "accessRole": access_role}

                    return Exec()

            return Call()

        def events(self):
            class Events:
                def insert(self, calendarId, body):
                    class Exec:
                        def execute(self_inner):
                            return {
                                "id": created_id,
                                "summary": body["summary"],
                                "description": body.get("description") or "",
                                "start": body["start"],
                                "end": body["end"],
                            }

                    return Exec()

                def get(self, calendarId, eventId):
                    class Exec:
                        def execute(self_inner):
                            return {
                                "id": eventId,
                                "summary": "CHAGAS DEMO V2",
                                "start": {"dateTime": "2026-12-20T09:00:00-03:00"},
                                "end": {"dateTime": "2026-12-20T09:30:00-03:00"},
                            }

                    return Exec()

                def patch(self, calendarId, eventId, body):
                    class Exec:
                        def execute(self_inner):
                            return {
                                "id": eventId,
                                "summary": "CHAGAS DEMO V2",
                                "start": body.get("start") or {"dateTime": "2026-12-21T11:00:00-03:00"},
                                "end": body.get("end") or {"dateTime": "2026-12-21T11:30:00-03:00"},
                            }

                    return Exec()

            return Events()

    return Service()


def test_dos_sc_aprobados_writer_vs_reader_en_mismo_calendario(tmp_path):
    """SC writer agenda; SC reader recibe aviso de solo lectura aunque el writer ya autorizó."""
    tokens = tmp_path / "tokens"
    tokens.mkdir()
    creds = tmp_path / "creds.json"
    creds.write_text("{}", encoding="utf-8")
    audit = tmp_path / "audit"
    (audit / "agenda").mkdir(parents=True)
    reader = GoogleCalendarClient(audit_dir=audit)

    sc_writer = CalendarWriteClient(credentials_file=creds, token_file=tokens / "101.json", usuario_id=101)
    sc_writer.token_file.write_text("{}", encoding="utf-8")
    sc_writer._service = lambda allow_interactive=False: _fake_service("writer", "evt-writer")  # type: ignore[method-assign]

    sc_reader = CalendarWriteClient(credentials_file=creds, token_file=tokens / "202.json", usuario_id=202)
    sc_reader.token_file.write_text("{}", encoding="utf-8")
    sc_reader._service = lambda allow_interactive=False: _fake_service("reader", "evt-reader")  # type: ignore[method-assign]

    # El writer ya autorizó y puede agendar.
    assert sc_writer.connected() and sc_reader.connected()
    assert sc_writer.token_file != sc_reader.token_file
    ok = agendar_cita(
        protocolo="CHAGAS",
        participante_id="DEMO100-010",
        nombre="Participante",
        visita="V2",
        medico="GABI",
        day=date(2026, 12, 20),
        hora_inicio="09:00",
        calendar_id="cal-prueba",
        usuario_id=101,
        writer=sc_writer,
        reader=reader,
    )
    assert ok["ok"] is True
    assert ok["event_id"] == "evt-writer"

    # El reader, con su propio token, sigue bloqueado aunque el writer ya haya autorizado.
    with pytest.raises(CalendarWriteDenied) as exc:
        agendar_cita(
            protocolo="CHAGAS",
            participante_id="DEMO100-011",
            nombre="Otro",
            visita="V2",
            medico="GABI",
            day=date(2026, 12, 20),
            hora_inicio="10:00",
            calendar_id="cal-prueba",
            usuario_id=202,
            writer=sc_reader,
            reader=reader,
        )
    assert str(exc.value) == SIN_PERMISO_EDICION

    with pytest.raises(CalendarWriteDenied):
        reprogramar_cita(
            cita_id="cal-prueba|evt-writer",
            day=date(2026, 12, 21),
            hora_inicio="11:00",
            usuario_id=202,
            writer=sc_reader,
            reader=reader,
        )


def test_identidad_sc_aprobado_y_admin_no_tiene_escritura_por_diseno():
    from datetime import timezone

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.clinical.calendar_write_api import _exigir_sc_cemedic
    from app.clinical.contexto import ContextoCentro
    from app.clinical.models import Asignacion, Base, Centro, Rol, Usuario
    from fastapi import HTTPException

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        rol_sc = Rol(codigo="coordinador", nombre="Coordinador")
        rol_admin = Rol(codigo="administrador", nombre="Administrador")
        session.add_all([rol_sc, rol_admin])
        session.flush()
        sc = Usuario(
            nombre_para_mostrar="SC A",
            cuenta="sc-a",
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
            correo_institucional="sc.a@cemedic.example",
            correo_institucional_confirmado=True,
        )
        admin = Usuario(nombre_para_mostrar="Admin", cuenta="admin", activo=True, estado_cuenta="aprobado", creado_en=ahora)
        pendiente = Usuario(nombre_para_mostrar="SC pend", cuenta="sc-p", activo=True, estado_cuenta="pendiente", creado_en=ahora)
        session.add_all([sc, admin, pendiente])
        session.flush()
        session.add_all([
            Asignacion(usuario_id=sc.id, rol_id=rol_sc.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=admin.id, rol_id=rol_admin.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=pendiente.id, rol_id=rol_sc.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        ])
        session.commit()

        ok = _exigir_sc_cemedic(session, ContextoCentro(usuario_id=sc.id, centro_id=centro.id))
        assert ok.id == sc.id

        with pytest.raises(HTTPException) as admin_exc:
            _exigir_sc_cemedic(session, ContextoCentro(usuario_id=admin.id, centro_id=centro.id))
        assert admin_exc.value.status_code == 403
        assert "Study Coordinator" in str(admin_exc.value.detail)

        with pytest.raises(HTTPException) as pend_exc:
            _exigir_sc_cemedic(session, ContextoCentro(usuario_id=pendiente.id, centro_id=centro.id))
        assert pend_exc.value.status_code == 401
        assert "identidad" in str(pend_exc.value.detail).casefold()

        sc.correo_institucional_confirmado = False
        session.commit()
        with pytest.raises(HTTPException) as correo_exc:
            _exigir_sc_cemedic(session, ContextoCentro(usuario_id=sc.id, centro_id=centro.id))
        assert correo_exc.value.status_code == 403
        assert "correo institucional" in str(correo_exc.value.detail).casefold()


def test_api_escritura_usa_sesion_y_rechaza_spoof_x_usuario_id():
    """Desde la sesión del SC reader, X-Usuario-Id del writer no alcanza para escribir."""
    from datetime import timezone

    from fastapi import HTTPException, Response
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from starlette.requests import Request

    from app.clinical.contexto import contexto_escritura_calendar
    from app.clinical.models import Asignacion, Base, Centro, Rol, Usuario
    from app.clinical.sesion_piloto import hash_clave, abrir

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        rol_sc = Rol(codigo="coordinador", nombre="Coordinador")
        session.add(rol_sc)
        session.flush()
        writer = Usuario(
            nombre_para_mostrar="SC Writer",
            cuenta="sc.writer",
            clave_hash=hash_clave("clave-w"),
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
        )
        reader = Usuario(
            nombre_para_mostrar="SC Reader",
            cuenta="sc.reader",
            clave_hash=hash_clave("clave-r"),
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
        )
        session.add_all([writer, reader])
        session.flush()
        session.add_all([
            Asignacion(usuario_id=writer.id, rol_id=rol_sc.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=reader.id, rol_id=rol_sc.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        ])
        respuesta = Response()
        abrir(session, reader.id, respuesta)
        session.commit()
        cookie = respuesta.headers["set-cookie"].split(";", 1)[0]
        writer_id, reader_id, centro_id = writer.id, reader.id, centro.id

        # Spoof: cookie del reader + X-Usuario-Id del writer → rechazo.
        spoof = Request(
            {
                "type": "http",
                "headers": [
                    (b"cookie", cookie.encode()),
                    (b"x-usuario-id", str(writer_id).encode()),
                    (b"x-centro-id", str(centro_id).encode()),
                ],
                "query_string": b"",
            }
        )
        with pytest.raises(HTTPException) as spoof_exc:
            contexto_escritura_calendar(spoof, session)
        assert spoof_exc.value.status_code == 403
        assert "sesión" in str(spoof_exc.value.detail).casefold()

        # Sin spoof: la API toma el usuario_id de la cookie del reader.
        legit = Request(
            {
                "type": "http",
                "headers": [
                    (b"cookie", cookie.encode()),
                    (b"x-centro-id", str(centro_id).encode()),
                ],
                "query_string": b"",
            }
        )
        ctx = contexto_escritura_calendar(legit, session)
        assert ctx.usuario_id == reader_id
        assert ctx.usuario_id != writer_id

        # Sin cookie: no hay escritura aunque venga X-Usuario-Id del writer.
        sin_sesion = Request(
            {
                "type": "http",
                "headers": [
                    (b"x-usuario-id", str(writer_id).encode()),
                    (b"x-centro-id", str(centro_id).encode()),
                ],
                "query_string": b"",
            }
        )
        with pytest.raises(HTTPException) as sin_exc:
            contexto_escritura_calendar(sin_sesion, session)
        assert sin_exc.value.status_code == 401


def test_autorizar_vincula_cuenta_google_al_sc(tmp_path):
    """Al autorizar el token, la cuenta Google queda ligada solo a ese SC."""
    from datetime import timezone

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.calendar.write_client import (
        CalendarWriteClient,
        guardar_vinculo_google,
        leer_vinculo_google,
        meta_path_para_usuario,
    )
    from app.clinical.models import Base, Usuario

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        sc = Usuario(
            nombre_para_mostrar="SC Writer",
            cuenta="sc.w",
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
            cuenta_google_calendar="",
        )
        otro = Usuario(
            nombre_para_mostrar="SC Otro",
            cuenta="sc.o",
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
            cuenta_google_calendar="",
        )
        session.add_all([sc, otro])
        session.flush()
        sc_id, otro_id = sc.id, otro.id

        tokens = tmp_path / "tokens"
        tokens.mkdir()
        cuenta = "sc.writer@cemedic.example"
        payload = guardar_vinculo_google(sc_id, cuenta, tokens_dir=tokens)
        assert payload["usuario_id"] == sc_id
        assert payload["cuenta_google"] == cuenta
        assert meta_path_para_usuario(sc_id, tokens).is_file()
        assert leer_vinculo_google(sc_id, tokens_dir=tokens)["cuenta_google"] == cuenta
        assert leer_vinculo_google(otro_id, tokens_dir=tokens) is None

        sc.cuenta_google_calendar = cuenta
        session.commit()
        assert session.get(Usuario, sc_id).cuenta_google_calendar == cuenta
        assert session.get(Usuario, otro_id).cuenta_google_calendar == ""

        # Interactive auth path also persists the vínculo for that SC.
        writer = CalendarWriteClient(
            credentials_file=tmp_path / "creds.json",
            token_file=tokens / f"{sc_id}.json",
            usuario_id=sc_id,
        )
        writer.credentials_file.write_text("{}", encoding="utf-8")
        writer.token_file.write_text("{}", encoding="utf-8")

        class Service:
            def calendars(self):
                class Call:
                    def get(self, calendarId):
                        class Exec:
                            def execute(self_inner):
                                assert calendarId == "primary"
                                return {"id": "writer.google@cemedic.example", "summary": "SC Writer"}

                        return Exec()

                return Call()

        assert writer.cuenta_google_del_servicio(Service()) == "writer.google@cemedic.example"
        guardar_vinculo_google(sc_id, writer.cuenta_google_del_servicio(Service()), tokens_dir=tokens)
        assert leer_vinculo_google(sc_id, tokens_dir=tokens)["cuenta_google"] == "writer.google@cemedic.example"
        assert leer_vinculo_google(otro_id, tokens_dir=tokens) is None


def test_writer_agendar_y_reprogramar_conserva_event_id_y_cita_id(tmp_path):
    """Con el SC writer: agendar crea el evento; reprogramar patch del mismo event_id/cita_id."""
    audit = tmp_path / "audit"
    (audit / "agenda").mkdir(parents=True)
    reader = GoogleCalendarClient(audit_dir=audit)
    creds = tmp_path / "creds.json"
    creds.write_text("{}", encoding="utf-8")
    tokens = tmp_path / "tokens"
    tokens.mkdir()
    sc_writer = CalendarWriteClient(credentials_file=creds, token_file=tokens / "501.json", usuario_id=501)
    sc_writer.token_file.write_text("{}", encoding="utf-8")
    sc_writer._service = lambda allow_interactive=False: _fake_service("writer", "evt-estable")  # type: ignore[method-assign]

    agendado = agendar_cita(
        protocolo="CHAGAS",
        participante_id="DEMO100-501",
        nombre="Participante",
        visita="V2",
        medico="GABI",
        day=date(2026, 12, 20),
        hora_inicio="09:00",
        calendar_id="cal-prueba",
        usuario_id=501,
        writer=sc_writer,
        reader=reader,
    )
    assert agendado["ok"] is True
    assert agendado["event_id"] == "evt-estable"
    cita_id = f"cal-prueba|{agendado['event_id']}"
    assert any(v["id"].startswith(cita_id) for v in agendado["visitas"])

    reprogramado = reprogramar_cita(
        cita_id=cita_id,
        day=date(2026, 12, 22),
        hora_inicio="14:00",
        usuario_id=501,
        writer=sc_writer,
        reader=reader,
    )
    assert reprogramado["ok"] is True
    assert reprogramado["event_id"] == "evt-estable"
    assert reprogramado["cita_id"] == cita_id
    assert cita_id in reprogramado["ids"]
    assert reprogramado["event_id"] == agendado["event_id"]

    vieja = load_agenda(audit, date(2026, 12, 20))
    nueva = load_agenda(audit, date(2026, 12, 22))
    assert vieja is not None and all(not str(v.id).startswith(cita_id) for v in vieja.visits)
    assert nueva is not None and any(str(v.id) == cita_id for v in nueva.visits)

def test_oauth_cuenta_distinta_deja_token_previo_intacto(tmp_path, monkeypatch):
    """Si el SC elige otra cuenta Google, no se guarda y la conexión anterior queda igual."""
    import json

    from app.calendar import oauth_write
    from app.calendar.oauth_write import CUENTA_DISTINTA, completar_autorizacion
    from app.calendar.write_client import guardar_vinculo_google, leer_vinculo_google, token_path_para_usuario

    tokens = tmp_path / "tokens"
    tokens.mkdir()
    creds = tmp_path / "creds.json"
    creds.write_text(
        json.dumps(
            {
                "web": {
                    "client_id": "x",
                    "client_secret": "y",
                    "redirect_uris": ["http://localhost:8000/api/clinical/calendar/callback"],
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            }
        ),
        encoding="utf-8",
    )
    usuario_id = 77
    token_previo = token_path_para_usuario(usuario_id, tokens)
    token_previo.write_text(json.dumps({"token": "previo"}), encoding="utf-8")
    guardar_vinculo_google(usuario_id, "sc.ok@cemedic.example", tokens_dir=tokens)
    antes = token_previo.read_text(encoding="utf-8")

    oauth_write.OAUTH_PENDING_DIR = tokens / "oauth_pending"
    oauth_write.OAUTH_PENDING_DIR.mkdir(parents=True)
    state = "state-test-1"
    (oauth_write.OAUTH_PENDING_DIR / f"{state}.json").write_text(
        json.dumps({"state": state, "usuario_id": usuario_id}),
        encoding="utf-8",
    )

    class FakeCreds:
        scopes = [oauth_write.WRITE_SCOPE]

        def to_json(self):
            return json.dumps({"token": "nuevo-no-debe-guardarse"})

    class FakeFlow:
        credentials = FakeCreds()
        redirect_uri = None

        def fetch_token(self, code):
            assert code == "codigo"

    monkeypatch.setattr("google_auth_oauthlib.flow.Flow.from_client_secrets_file", lambda *a, **k: FakeFlow())
    monkeypatch.setattr(
        oauth_write,
        "cuenta_google_desde_credenciales",
        lambda credentials, credentials_file=None: "otra.cuenta@gmail.com",
    )

    resultado = completar_autorizacion(
        code="codigo",
        state=state,
        usuario_sesion_id=usuario_id,
        correo_institucional="sc.ok@cemedic.example",
        credentials_file=creds,
        tokens_dir=tokens,
    )
    assert resultado["ok"] is False
    assert resultado["token_guardado"] is False
    assert CUENTA_DISTINTA in resultado["mensaje"]
    assert token_previo.read_text(encoding="utf-8") == antes
    assert leer_vinculo_google(usuario_id, tokens_dir=tokens)["cuenta_google"] == "sc.ok@cemedic.example"


def test_estado_conexion_y_desconectar(tmp_path):
    import json

    from app.calendar.oauth_write import (
        ESTADO_REQUIERE_RECONEXION,
        ESTADO_SIN_CONECTAR,
        desconectar,
        estado_conexion,
    )
    from app.calendar.write_client import guardar_vinculo_google, token_path_para_usuario

    tokens = tmp_path / "tokens"
    tokens.mkdir()
    creds = tmp_path / "c.json"
    creds.write_text("{}", encoding="utf-8")
    usuario_id = 88

    sin = estado_conexion(
        usuario_id,
        correo_institucional="a@b.c",
        correo_confirmado=True,
        tokens_dir=tokens,
        credentials_file=creds,
    )
    assert sin["estado"] == ESTADO_SIN_CONECTAR

    token_path_para_usuario(usuario_id, tokens).write_text(json.dumps({"refresh_token": "x"}), encoding="utf-8")
    guardar_vinculo_google(usuario_id, "a@b.c", tokens_dir=tokens)
    mal = estado_conexion(
        usuario_id,
        correo_institucional="a@b.c",
        correo_confirmado=True,
        tokens_dir=tokens,
        credentials_file=creds,
    )
    assert mal["estado"] == ESTADO_REQUIERE_RECONEXION

    desconectado = desconectar(usuario_id, tokens_dir=tokens)
    assert desconectado["desconectado"] is True
    assert not token_path_para_usuario(usuario_id, tokens).is_file()
    assert (
        estado_conexion(
            usuario_id,
            correo_institucional="a@b.c",
            correo_confirmado=True,
            tokens_dir=tokens,
            credentials_file=creds,
        )["estado"]
        == ESTADO_SIN_CONECTAR
    )

def test_dos_sc_mismo_calendario_writer_reader_y_correo_confirmado(tmp_path):
    """Writer edita; reader solo lectura; sin correo confirmado la API de escritura no deja pasar."""
    from datetime import timezone

    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.calendar.write_client import SIN_PERMISO_EDICION, CalendarWriteDenied
    from app.clinical.calendar_write_api import _exigir_sc_cemedic
    from app.clinical.contexto import ContextoCentro
    from app.clinical.models import Asignacion, Base, Centro, Rol, Usuario

    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo='82687', nombre='CEMEDIC', creado_en=ahora)
        session.add(centro)
        session.flush()
        rol = Rol(codigo='coordinador', nombre='Coordinador')
        session.add(rol)
        session.flush()
        writer = Usuario(
            nombre_para_mostrar='SC Writer',
            cuenta='sc.w',
            activo=True,
            estado_cuenta='aprobado',
            creado_en=ahora,
            correo_institucional='writer@cemedic.example',
            correo_institucional_confirmado=True,
        )
        reader = Usuario(
            nombre_para_mostrar='SC Reader',
            cuenta='sc.r',
            activo=True,
            estado_cuenta='aprobado',
            creado_en=ahora,
            correo_institucional='reader@cemedic.example',
            correo_institucional_confirmado=True,
        )
        sin_correo = Usuario(
            nombre_para_mostrar='SC Sin',
            cuenta='sc.s',
            activo=True,
            estado_cuenta='aprobado',
            creado_en=ahora,
            correo_institucional='',
            correo_institucional_confirmado=False,
        )
        session.add_all([writer, reader, sin_correo])
        session.flush()
        session.add_all([
            Asignacion(usuario_id=writer.id, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=reader.id, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=sin_correo.id, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        ])
        session.commit()
        assert _exigir_sc_cemedic(session, ContextoCentro(usuario_id=writer.id, centro_id=centro.id)).id == writer.id
        with pytest.raises(HTTPException) as sin_exc:
            _exigir_sc_cemedic(session, ContextoCentro(usuario_id=sin_correo.id, centro_id=centro.id))
        assert sin_exc.value.status_code == 403

        # Pierde el rol SC → escritura bloqueada aunque exista token.
        from sqlalchemy import select as sa_select

        for asig in session.scalars(
            sa_select(Asignacion).where(Asignacion.usuario_id == writer.id, Asignacion.hasta.is_(None))
        ):
            asig.hasta = ahora
        session.commit()
        with pytest.raises(HTTPException) as rol_exc:
            _exigir_sc_cemedic(session, ContextoCentro(usuario_id=writer.id, centro_id=centro.id))
        assert rol_exc.value.status_code == 403

    creds = tmp_path / 'creds.json'
    creds.write_text('{}', encoding='utf-8')
    tokens = tmp_path / 'tokens'
    tokens.mkdir()
    audit = tmp_path / 'audit'
    (audit / 'agenda').mkdir(parents=True)
    reader_cal = GoogleCalendarClient(audit_dir=audit)

    sc_writer = CalendarWriteClient(credentials_file=creds, token_file=tokens / '1.json', usuario_id=1)
    sc_writer.token_file.write_text('{}', encoding='utf-8')
    sc_writer._service = lambda allow_interactive=False: _fake_service('writer', 'evt-duo')  # type: ignore[method-assign]
    sc_reader = CalendarWriteClient(credentials_file=creds, token_file=tokens / '2.json', usuario_id=2)
    sc_reader.token_file.write_text('{}', encoding='utf-8')
    sc_reader._service = lambda allow_interactive=False: _fake_service('reader', 'evt-duo')  # type: ignore[method-assign]

    ok = agendar_cita(
        protocolo='CHAGAS',
        participante_id='DEMO-DUO',
        nombre='Participante',
        visita='V2',
        medico='GABI',
        day=date(2026, 12, 20),
        hora_inicio='09:00',
        calendar_id='cal-prueba',
        usuario_id=1,
        writer=sc_writer,
        reader=reader_cal,
    )
    cita_id = f"cal-prueba|{ok['event_id']}"
    assert ok["event_id"] == "evt-duo"

    with pytest.raises(CalendarWriteDenied) as exc:
        reprogramar_cita(cita_id=cita_id, day=date(2026, 12, 21), hora_inicio='10:00', usuario_id=2, writer=sc_reader, reader=reader_cal)
    assert str(exc.value) == SIN_PERMISO_EDICION

    repro = reprogramar_cita(cita_id=cita_id, day=date(2026, 12, 21), hora_inicio='10:00', usuario_id=1, writer=sc_writer, reader=reader_cal)
    assert repro['event_id'] == 'evt-duo'
    assert repro['cita_id'] == cita_id


def test_admin_confirma_correo_institucional_sc():
    from datetime import timezone

    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.clinical.models import Asignacion, Base, Centro, Rol, Usuario
    from app.clinical.sesion_piloto import confirmar_correo_institucional, listar_sc_correo

    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo='82687', nombre='CEMEDIC', creado_en=ahora)
        session.add(centro)
        session.flush()
        rol_sc = Rol(codigo='coordinador', nombre='Coordinador')
        rol_admin = Rol(codigo='administrador', nombre='Administrador')
        session.add_all([rol_sc, rol_admin])
        session.flush()
        admin = Usuario(nombre_para_mostrar='Admin', cuenta='admin', activo=True, estado_cuenta='aprobado', creado_en=ahora)
        sc = Usuario(nombre_para_mostrar='SC', cuenta='sc', activo=True, estado_cuenta='aprobado', creado_en=ahora)
        session.add_all([admin, sc])
        session.flush()
        session.add_all([
            Asignacion(usuario_id=admin.id, rol_id=rol_admin.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=sc.id, rol_id=rol_sc.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        ])
        session.commit()
        lista = listar_sc_correo(session, admin.id, centro.id)
        assert any(item['usuario_id'] == sc.id for item in lista['usuarios'])
        ok = confirmar_correo_institucional(session, admin.id, centro.id, sc.id, 'sc@cemedic.example')
        assert ok['correo_institucional_confirmado'] is True
        assert session.get(Usuario, sc.id).correo_institucional == 'sc@cemedic.example'
        with pytest.raises(HTTPException):
            confirmar_correo_institucional(session, sc.id, centro.id, sc.id, 'otro@cemedic.example')
