"""Puente extensión: X-Usuario-Id válido cuando no hay cookie de sesión."""

from datetime import datetime, timezone
from unittest.mock import MagicMock

from fastapi import HTTPException, Request
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clinical.contexto import contexto_extension, resolver_contexto
from app.clinical.models import Asignacion, Base, Centro, Rol, Usuario


def test_resolver_usuario_7_centro_unico():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        session.add(Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora))
        session.flush()
        centro_id = session.query(Centro).one().id
        session.add(
            Usuario(
                id=7,
                nombre_para_mostrar="Pablo",
                activo=True,
                estado_cuenta="aprobado",
                creado_en=ahora,
            )
        )
        session.add(Rol(id=1, codigo="investigador", nombre="Investigador"))
        session.flush()
        session.add(
            Asignacion(
                usuario_id=7,
                centro_id=centro_id,
                rol_id=1,
                desde=ahora,
                creado_en=ahora,
            )
        )
        session.commit()
        ctx = resolver_contexto(session, 7, None)
        assert ctx.usuario_id == 7
        assert ctx.centro_id == centro_id


def test_contexto_extension_fallback_header_sin_cookie(monkeypatch):
    monkeypatch.setenv("STUDYFLOW_IDENTIDAD", "sesion")
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    session = Session(engine)
    session.add(Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora))
    session.flush()
    centro_id = session.query(Centro).one().id
    session.add(
        Usuario(id=7, nombre_para_mostrar="Pablo", activo=True, estado_cuenta="aprobado", creado_en=ahora)
    )
    session.add(Rol(id=1, codigo="investigador", nombre="Investigador"))
    session.flush()
    session.add(Asignacion(usuario_id=7, centro_id=centro_id, rol_id=1, desde=ahora, creado_en=ahora))
    session.commit()

    def _fake_cookie(_session, _request):
        raise HTTPException(status_code=401, detail="sesión no iniciada")

    monkeypatch.setattr("app.clinical.contexto.usuario_desde_cookie", _fake_cookie)

    request = MagicMock(spec=Request)
    request.headers = {"X-Usuario-Id": "7"}
    ctx = contexto_extension(request, session)
    assert ctx.usuario_id == 7
    assert ctx.centro_id == centro_id
    session.close()
