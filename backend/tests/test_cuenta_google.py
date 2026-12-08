"""Vínculo Google por usuario (Mi cuenta) y roles médico / SC lector / SC editor."""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.calendar.agenda_write import agendar_cita, reprogramar_cita
from app.calendar.google_client import GoogleCalendarClient
from app.calendar.write_client import SIN_PERMISO_EDICION, CalendarWriteClient, CalendarWriteDenied
from app.clinical.calendar_write_api import _exigir_sc_cemedic
from app.clinical.contexto import ContextoCentro
from app.clinical.models import Asignacion, Base, Centro, Rol, Usuario
from app.clinical.sesion_piloto import confirmar_correo_institucional, listar_usuarios_correo
from app.cuenta_google.oauth import (
    CUENTA_DISTINTA,
    SCOPE_CALENDAR_READONLY,
    SCOPE_EMAIL,
    completar_autorizacion,
    desconectar_cuenta,
    estado_vinculo,
    guardar_meta,
    scopes_lectura_para_roles,
    token_path,
)


def test_scopes_lectura_segun_rol():
    medico = scopes_lectura_para_roles({"subinvestigador"})
    assert SCOPE_EMAIL in medico
    assert SCOPE_CALENDAR_READONLY in medico
    lab = scopes_lectura_para_roles({"laboratorio"})
    assert SCOPE_EMAIL in lab
    assert SCOPE_CALENDAR_READONLY not in lab
    sc = scopes_lectura_para_roles({"coordinador"})
    assert SCOPE_CALENDAR_READONLY in sc
    assert any("drive" in s for s in sc)


def test_fetch_token_relaja_cambio_de_scopes(monkeypatch):
    """Misma cuenta Google con roles distintos puede devolver scopes extras (Drive, etc.)."""
    import os

    from app.cuenta_google.oauth import _fetch_token

    visto: dict = {}

    class Flujo:
        def fetch_token(self, code):
            visto["code"] = code
            visto["relax"] = os.environ.get("OAUTHLIB_RELAX_TOKEN_SCOPE")

    monkeypatch.delenv("OAUTHLIB_RELAX_TOKEN_SCOPE", raising=False)
    _fetch_token(Flujo(), "codigo-x")
    assert visto == {"code": "codigo-x", "relax": "1"}
    assert "OAUTHLIB_RELAX_TOKEN_SCOPE" not in os.environ


def test_hints_oauth_institucional_y_include_granted_scopes_minuscula(tmp_path, monkeypatch):

    """Google rechaza include_granted_scopes=True; login_hint debe ser el correo institucional."""
    import json
    from urllib.parse import parse_qs, urlparse

    from app.cuenta_google import oauth as oauth_mod
    from app.cuenta_google.oauth import _hints_cuenta, enlace_consentimiento

    assert _hints_cuenta("Pablo@Cemedic.com.ar") == {
        "login_hint": "pablo@cemedic.com.ar",
        "hd": "cemedic.com.ar",
    }
    assert _hints_cuenta("persona@gmail.com") == {"login_hint": "persona@gmail.com"}
    assert "hd" not in _hints_cuenta("persona@gmail.com")

    creds = tmp_path / "client.json"
    creds.write_text(
        json.dumps(
            {
                "web": {
                    "client_id": "x.apps.googleusercontent.com",
                    "client_secret": "s",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                    "redirect_uris": [oauth_mod.REDIRECT_URI],
                }
            }
        ),
        encoding="utf-8",
    )
    oauth_mod.OAUTH_PENDING_DIR = tmp_path / "pending"
    oauth_mod.OAUTH_PENDING_DIR.mkdir()

    capturados: dict = {}

    class FakeFlow:
        redirect_uri = ""

        @classmethod
        def from_client_secrets_file(cls, *a, **k):
            return cls()

        def authorization_url(self, **kwargs):
            capturados.update(kwargs)
            q = "&".join(f"{k}={v}" for k, v in kwargs.items() if k != "state")
            return f"https://accounts.google.com/o/oauth2/auth?{q}&state={kwargs.get('state')}", kwargs.get("state")

    monkeypatch.setattr("google_auth_oauthlib.flow.Flow.from_client_secrets_file", FakeFlow.from_client_secrets_file)
    url = enlace_consentimiento(
        7,
        {"administrador"},
        correo_institucional="pablopuleio@cemedic.com.ar",
        credentials_file=creds,
    )
    assert capturados.get("include_granted_scopes") == "true"
    assert capturados.get("include_granted_scopes") is not True
    assert capturados.get("login_hint") == "pablopuleio@cemedic.com.ar"
    assert capturados.get("hd") == "cemedic.com.ar"
    params = parse_qs(urlparse(url).query)
    assert params.get("include_granted_scopes") == ["true"]
    assert params.get("login_hint") == ["pablopuleio@cemedic.com.ar"]


def test_admin_confirma_correo_medico_y_sc():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        rol_sc = Rol(codigo="coordinador", nombre="Coordinador")
        rol_med = Rol(codigo="subinvestigador", nombre="Sub-investigador")
        rol_admin = Rol(codigo="administrador", nombre="Administrador")
        session.add_all([rol_sc, rol_med, rol_admin])
        session.flush()
        admin = Usuario(nombre_para_mostrar="Admin", cuenta="admin", activo=True, estado_cuenta="aprobado", creado_en=ahora)
        medico = Usuario(nombre_para_mostrar="Médico", cuenta="med", activo=True, estado_cuenta="aprobado", creado_en=ahora)
        sc = Usuario(nombre_para_mostrar="SC", cuenta="sc", activo=True, estado_cuenta="aprobado", creado_en=ahora)
        session.add_all([admin, medico, sc])
        session.flush()
        session.add_all([
            Asignacion(usuario_id=admin.id, rol_id=rol_admin.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=medico.id, rol_id=rol_med.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=sc.id, rol_id=rol_sc.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        ])
        session.commit()
        lista = listar_usuarios_correo(session, admin.id, centro.id)
        ids = {item["usuario_id"] for item in lista["usuarios"]}
        assert medico.id in ids and sc.id in ids
        ok_med = confirmar_correo_institucional(session, admin.id, centro.id, medico.id, "medico@cemedic.example")
        ok_sc = confirmar_correo_institucional(session, admin.id, centro.id, sc.id, "sc@cemedic.example")
        assert ok_med["correo_institucional_confirmado"] and ok_sc["correo_institucional_confirmado"]


def test_oauth_cuenta_distinta_deja_previa(tmp_path, monkeypatch):
    import json

    from app.cuenta_google import oauth as oauth_mod

    tokens = tmp_path / "tokens"
    tokens.mkdir()
    creds = tmp_path / "creds.json"
    creds.write_text(
        json.dumps(
            {
                "web": {
                    "client_id": "x",
                    "client_secret": "y",
                    "redirect_uris": ["http://localhost:8000/api/cuenta/google/callback"],
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            }
        ),
        encoding="utf-8",
    )
    usuario_id = 15
    path = token_path(usuario_id, tokens)
    path.write_text(json.dumps({"token": "previo"}), encoding="utf-8")
    guardar_meta(usuario_id, "ok@cemedic.example", [SCOPE_EMAIL], tokens_dir=tokens)
    antes = path.read_text(encoding="utf-8")

    oauth_mod.OAUTH_PENDING_DIR = tokens / "pending"
    oauth_mod.OAUTH_PENDING_DIR.mkdir()
    state = "st-1"
    (oauth_mod.OAUTH_PENDING_DIR / f"{state}.json").write_text(
        json.dumps({"state": state, "usuario_id": usuario_id, "scopes": [SCOPE_EMAIL]}),
        encoding="utf-8",
    )

    class FakeCreds:
        scopes = [SCOPE_EMAIL]

        def to_json(self):
            return json.dumps({"token": "nuevo"})

    class FakeFlow:
        credentials = FakeCreds()
        redirect_uri = None

        def fetch_token(self, code):
            assert code == "c"

    monkeypatch.setattr("google_auth_oauthlib.flow.Flow.from_client_secrets_file", lambda *a, **k: FakeFlow())
    monkeypatch.setattr(oauth_mod, "correo_desde_credenciales", lambda credentials: "otra@gmail.com")

    resultado = completar_autorizacion(
        code="c",
        state=state,
        usuario_sesion_id=usuario_id,
        correo_institucional="ok@cemedic.example",
        credentials_file=creds,
        tokens_dir=tokens,
    )
    assert resultado["ok"] is False
    assert CUENTA_DISTINTA in resultado["mensaje"]
    assert path.read_text(encoding="utf-8") == antes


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


def test_medico_sc_lector_sc_editor(tmp_path):
    """Médico conecta identidad; SC lector aviso al agendar; SC editor agenda y reprograma mismos IDs."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        rol_sc = Rol(codigo="coordinador", nombre="Coordinador")
        rol_med = Rol(codigo="subinvestigador", nombre="Médico")
        session.add_all([rol_sc, rol_med])
        session.flush()
        medico = Usuario(
            nombre_para_mostrar="Dra",
            cuenta="dra",
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
            correo_institucional="dra@cemedic.example",
            correo_institucional_confirmado=True,
            cuenta_google_calendar="dra@cemedic.example",
        )
        lector = Usuario(
            nombre_para_mostrar="SC Lector",
            cuenta="sc.r",
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
            correo_institucional="lector@cemedic.example",
            correo_institucional_confirmado=True,
            cuenta_google_calendar="lector@cemedic.example",
        )
        editor = Usuario(
            nombre_para_mostrar="SC Editor",
            cuenta="sc.e",
            activo=True,
            estado_cuenta="aprobado",
            creado_en=ahora,
            correo_institucional="editor@cemedic.example",
            correo_institucional_confirmado=True,
            cuenta_google_calendar="editor@cemedic.example",
        )
        session.add_all([medico, lector, editor])
        session.flush()
        session.add_all([
            Asignacion(usuario_id=medico.id, rol_id=rol_med.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=lector.id, rol_id=rol_sc.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
            Asignacion(usuario_id=editor.id, rol_id=rol_sc.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        ])
        session.commit()

        # Médico: no puede agendar; sí queda como usuario aprobado con correo (atención es SF).
        with pytest.raises(HTTPException) as med_exc:
            _exigir_sc_cemedic(session, ContextoCentro(usuario_id=medico.id, centro_id=centro.id))
        assert med_exc.value.status_code == 403

        assert _exigir_sc_cemedic(session, ContextoCentro(usuario_id=lector.id, centro_id=centro.id)).id == lector.id
        assert _exigir_sc_cemedic(session, ContextoCentro(usuario_id=editor.id, centro_id=centro.id)).id == editor.id

    tokens = tmp_path / "tokens"
    tokens.mkdir()
    # Simula vínculo de cuenta del médico (Mi cuenta).
    guardar_meta(99, "dra@cemedic.example", [SCOPE_EMAIL], tokens_dir=tokens)
    token_path(99, tokens).write_text("{}", encoding="utf-8")
    assert estado_vinculo(99, correo_institucional="dra@cemedic.example", correo_confirmado=True, tokens_dir=tokens)[
        "token_en_servidor"
    ]

    creds = tmp_path / "c.json"
    creds.write_text("{}", encoding="utf-8")
    audit = tmp_path / "audit"
    (audit / "agenda").mkdir(parents=True)
    reader = GoogleCalendarClient(audit_dir=audit)

    sc_editor = CalendarWriteClient(credentials_file=creds, token_file=tokens / "editor.json", usuario_id=3)
    sc_editor.token_file.write_text("{}", encoding="utf-8")
    sc_editor._service = lambda allow_interactive=False: _fake_service("writer", "evt-ed")  # type: ignore[method-assign]

    sc_lector = CalendarWriteClient(credentials_file=creds, token_file=tokens / "lector.json", usuario_id=2)
    sc_lector.token_file.write_text("{}", encoding="utf-8")
    sc_lector._service = lambda allow_interactive=False: _fake_service("reader", "evt-rd")  # type: ignore[method-assign]

    with pytest.raises(CalendarWriteDenied) as aviso:
        agendar_cita(
            protocolo="CHAGAS",
            participante_id="X-1",
            nombre="P",
            visita="V2",
            medico="GABI",
            day=date(2026, 12, 20),
            hora_inicio="09:00",
            calendar_id="cal-prueba",
            usuario_id=2,
            writer=sc_lector,
            reader=reader,
        )
    assert str(aviso.value) == SIN_PERMISO_EDICION

    ok = agendar_cita(
        protocolo="CHAGAS",
        participante_id="X-2",
        nombre="P",
        visita="V2",
        medico="GABI",
        day=date(2026, 12, 20),
        hora_inicio="10:00",
        calendar_id="cal-prueba",
        usuario_id=3,
        writer=sc_editor,
        reader=reader,
    )
    cita_id = f"cal-prueba|{ok['event_id']}"
    repro = reprogramar_cita(
        cita_id=cita_id,
        day=date(2026, 12, 21),
        hora_inicio="11:00",
        usuario_id=3,
        writer=sc_editor,
        reader=reader,
    )
    assert repro["event_id"] == ok["event_id"] == "evt-ed"
    assert repro["cita_id"] == cita_id

    desconectar_cuenta(99, tokens_dir=tokens)
    assert not token_path(99, tokens).is_file()
