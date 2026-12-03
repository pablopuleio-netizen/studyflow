from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clinical.catalog import PERMISOS, ROLES
from app.clinical.database import postgres_status
from app.clinical.models import (
    Asignacion,
    AuditoriaInmutable,
    Base,
    Centro,
    EventoAuditoria,
    Permiso,
    Protocolo,
    ProtocoloCentro,
    Rol,
    Usuario,
)


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return Session(engine)


def _now():
    return datetime.now(timezone.utc)


def test_asignacion_exige_un_solo_alcance():
    session = _session()
    ahora = _now()
    usuario = Usuario(nombre_para_mostrar="Coordinación de prueba", activo=True, creado_en=ahora)
    rol = Rol(codigo="coordinador", nombre="Coordinador")
    centro = Centro(codigo="C1", nombre="Centro de prueba", creado_en=ahora)
    session.add_all([usuario, rol, centro])
    session.flush()
    session.add(Asignacion(usuario_id=usuario.id, rol_id=rol.id, centro_id=None, protocolo_centro_id=None, desde=ahora, creado_en=ahora))
    with pytest.raises(IntegrityError):
        session.commit()


def test_asignacion_por_centro_y_por_protocolo_centro():
    session = _session()
    ahora = _now()
    usuario = Usuario(nombre_para_mostrar="Coordinación de prueba", activo=True, creado_en=ahora)
    rol = Rol(codigo="coordinador", nombre="Coordinador")
    centro = Centro(codigo="C1", nombre="Centro de prueba", creado_en=ahora)
    session.add_all([usuario, rol, centro])
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="DEMO", titulo="Protocolo de prueba", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    enlace = ProtocoloCentro(protocolo_id=protocolo.id, centro_id=centro.id, numero_de_centro="1", estado="activo", creado_en=ahora)
    session.add(enlace)
    session.flush()
    session.add(Asignacion(usuario_id=usuario.id, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora))
    session.add(Asignacion(usuario_id=usuario.id, rol_id=rol.id, protocolo_centro_id=enlace.id, desde=ahora, creado_en=ahora))
    session.commit()
    assert session.query(Asignacion).count() == 2


def test_auditoria_rechaza_cambios_y_bajas():
    session = _session()
    ahora = _now()
    session.add(EventoAuditoria(entidad="centro", entidad_id="1", accion="alta", ocurrido_en=ahora, despues={"codigo": "C1"}))
    session.commit()
    evento = session.query(EventoAuditoria).one()
    evento.accion = "cambio"
    with pytest.raises(AuditoriaInmutable):
        session.commit()
    session.rollback()
    session.delete(session.query(EventoAuditoria).one())
    with pytest.raises(AuditoriaInmutable):
        session.commit()


def test_catalogo_cubre_roles_y_funciones():
    assert len(ROLES) == 8
    assert len(PERMISOS) == 9


def test_postgres_no_se_informa_conectado_si_no_responde(monkeypatch):
    state = postgres_status("postgresql+psycopg://studyflow:studyflow@127.0.0.1:1/studyflow_clinical")
    assert state["connected"] is False
    assert state["reason"]
