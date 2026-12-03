from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.laboratorio import alertas_de, aplicar_lectura, escalar, incorporar, marcar_archivo, referencias_de_listado, revisar
from app.clinical.models import (
    AlertaLaboratorio,
    Asignacion,
    Base,
    Centro,
    EventoAuditoria,
    Evolucion,
    Participante,
    Protocolo,
    Rol,
    Usuario,
    VisitaEjecucion,
)

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def _base(session, codigo, medico, sc):
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo=codigo, nombre=codigo, creado_en=ahora)
    session.add(centro)
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="P-" + codigo, titulo="P", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    participante = Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="PRUEBA", creado_en=ahora)
    session.add(participante)
    session.flush()
    visita = VisitaEjecucion(centro_id=centro.id, participante_id=participante.id, matriz_version_id=1, estado="borrador", definicion={}, creado_en=ahora)
    session.add_all([
        visita,
        Usuario(id=medico, nombre_para_mostrar="Medico", activo=True, creado_en=ahora),
        Usuario(id=sc, nombre_para_mostrar="SC", activo=True, creado_en=ahora),
    ])
    session.flush()
    session.add(Evolucion(centro_id=centro.id, visita_id=visita.id, texto="evolucion de prueba", creado_en=ahora, creado_por=medico))
    rol = session.scalar(select(Rol).where(Rol.codigo == "coordinador"))
    if rol is None:
        rol = Rol(codigo="coordinador", nombre="Coordinador")
        session.add(rol)
        session.flush()
    session.add(Asignacion(usuario_id=sc, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora))
    session.flush()
    return visita, protocolo


def test_asigna_al_medico_y_no_alerta_al_sc():
    session = Session(engine)
    visita, protocolo = _base(session, "LAB-1", 11, 12)
    recibido = datetime(2026, 11, 1, tzinfo=timezone.utc)
    fila = incorporar(session, visita, protocolo.id, "informe-1", recibido, 11)
    assert fila.medico_id == 11
    assert fila.participante_id == visita.participante_id
    assert [item.destinatario_id for item in alertas_de(session, visita.centro_id, 11)] == [11]
    assert alertas_de(session, visita.centro_id, 12) == []
    assert escalar(session, recibido + timedelta(days=6)) == 0
    assert alertas_de(session, visita.centro_id, 12) == []


def test_archivo_validado_apaga_y_desmarcar_reanuda():
    session = Session(engine)
    visita, protocolo = _base(session, "LAB-2", 21, 22)
    fila = incorporar(session, visita, protocolo.id, "informe-2", datetime(2026, 11, 1, tzinfo=timezone.utc), 21)
    marcar_archivo(session, fila, True, 21)
    assert alertas_de(session, visita.centro_id, 21) == []
    marcar_archivo(session, fila, False, 21)
    assert len(alertas_de(session, visita.centro_id, 21)) == 1


def test_revision_y_escalamiento_a_los_siete_dias():
    session = Session(engine)
    visita, protocolo = _base(session, "LAB-3", 31, 32)
    recibido = datetime(2026, 11, 1, tzinfo=timezone.utc)
    fila = incorporar(session, visita, protocolo.id, "informe-3", recibido, 31)
    escalar(session, recibido + timedelta(days=7))
    assert [item.motivo for item in alertas_de(session, visita.centro_id, 32)] == ["escalamiento"]
    revisar(session, fila, 31, recibido + timedelta(days=8), "sin significancia")
    assert fila.revisado_por == 31
    assert alertas_de(session, visita.centro_id, 31) == []
    assert alertas_de(session, visita.centro_id, 32) == []
    acciones = session.scalars(select(EventoAuditoria.accion).where(EventoAuditoria.entidad == "seguimiento_laboratorio", EventoAuditoria.entidad_id == str(fila.id))).all()
    assert "revision" in acciones and "alerta" in acciones


def test_la_lectura_usa_uploaded_y_no_alerta_si_validated():
    session = Session(engine)
    visita, protocolo = _base(session, "LAB-6", 61, 62)
    forms = [{
        "title": "Laboratorio",
        "fields": [
            {"_t": "FileUploadField", "value": {"path": "ref-pendiente", "validated": None, "uploaded": "2026-11-01T10:00:00+00:00"}},
            {"_t": "FileUploadField", "value": {"path": "ref-validado", "validated": True, "uploaded": "2026-11-01T10:00:00+00:00"}},
            {"_t": "FileUploadField", "value": None},
        ],
    }]
    assert aplicar_lectura(session, visita, protocolo.id, forms, 61) == 2
    assert aplicar_lectura(session, visita, protocolo.id, forms, 61) == 2
    assert len(alertas_de(session, visita.centro_id, 61)) == 1
    assert alertas_de(session, visita.centro_id, 62) == []


def test_el_listado_aporta_identificadores_sin_nombres():
    refs = referencias_de_listado({
        "patients": {"count": 2, "data": [{"fullName": "No copiar", "numberInProtocol": "P-1", "visits": [{"id": 10, "crossVersionId": 1526}]}]}
    })
    assert refs == [{"numberInProtocol": "P-1", "crossVersionId": 1526, "visita_id": 10}]
    assert "fullName" not in refs[0]


def test_otro_centro_no_ve_la_alerta():
    session = Session(engine)
    visita, protocolo = _base(session, "LAB-4", 41, 42)
    incorporar(session, visita, protocolo.id, "informe-4", datetime(2026, 11, 1, tzinfo=timezone.utc), 41)
    otro = Centro(codigo="LAB-5", nombre="LAB-5", creado_en=datetime.now(timezone.utc))
    session.add(otro)
    session.flush()
    assert alertas_de(session, otro.id, 41) == []
    assert session.scalar(select(AlertaLaboratorio).where(AlertaLaboratorio.centro_id == otro.id)) is None
