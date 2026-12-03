from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.laboratorio import recibir_puente, vincular_correspondencia
from app.clinical.laboratorio_api import sesion_clinica
from app.clinical.models import Asignacion, Base, Centro, CorrespondenciaUsuario, EventoAuditoria, EvolucionOrigen, Participante, Protocolo, ReferenciaExterna, Rol, Usuario

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def test_el_puente_no_guarda_nombres_y_no_duplica():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
    session.add(centro)
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    payload = {"dry_run": True, "protocolo": "J2A-MC-GZVA", "paginas": 3, "visitas": [{"numberInProtocol": "P-1", "visita_id": 10, "crossVersionId": 1526, "formularios": ["Laboratorio"], "laboratorios": [{"path": "ref-1", "uploaded": "2026-11-01T10:00:00+00:00", "validated": False}]}]}
    session.add(Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="YA", creado_en=ahora))
    session.flush()
    payload["visitas"].append({"numberInProtocol": "YA", "visita_id": 11, "crossVersionId": 1526, "formularios": ["Laboratorio"], "laboratorios": [{"path": "ref-1", "uploaded": "2026-11-01T10:00:00+00:00", "validated": False}]})
    payload["visitas"].append({"numberInProtocol": "P-1", "visita_id": 12, "crossVersionId": 99, "laboratorios": []})
    payload["omitidas"] = [{"motivo": "sin_cross_version", "visita_id": 99}]
    simulado = recibir_puente(session, centro.id, 1, payload)
    assert simulado["solo_lectura"] is True
    assert simulado["nuevos"] == ["P-1"]
    assert simulado["coincidentes"] == ["YA"]
    assert simulado["visitas_utilizables"] == 3
    assert simulado["visitas_omitidas"][0]["motivo"] == "sin_cross_version"
    assert len(simulado["referencias_laboratorio"]) == 2
    assert {fila["visita_id"] for fila in simulado["referencias_laboratorio"]} == {"10", "11"}
    assert session.scalar(select(ReferenciaExterna)) is None
    assert session.scalar(select(EventoAuditoria)) is None
    primera = recibir_puente(session, centro.id, 1, {**payload, "dry_run": False})
    assert primera["participantes_nuevos"] == 1
    assert primera["referencias_visita_nuevas"] == 3
    assert primera["referencias_laboratorio_nuevas"] == 2
    assert primera["alertas"] == 0
    segunda = recibir_puente(session, centro.id, 1, {**payload, "dry_run": False})
    assert segunda["participantes_nuevos"] == 0
    assert segunda["referencias_visita_nuevas"] == 0
    assert segunda["referencias_laboratorio_nuevas"] == 0
    assert session.scalar(select(Participante).where(Participante.codigo == "YA")) is not None
    with pytest.raises(HTTPException):
        recibir_puente(session, centro.id, 1, {"dry_run": True, "protocolo": "J2A-MC-GZVA", "visitas": [{"fullName": "No"}]})


def test_otro_centro_no_ve_los_codigos_y_un_cruce_contradictorio_se_omite():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    uno = Centro(codigo="82687-b", nombre="CEMEDIC", creado_en=ahora)
    otro = Centro(codigo="99999", nombre="Otro", creado_en=ahora)
    session.add_all([uno, otro])
    session.flush()
    propio = Protocolo(centro_id=uno.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    ajeno = Protocolo(centro_id=otro.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    session.add_all([propio, ajeno])
    session.flush()
    session.add(Participante(centro_id=uno.id, protocolo_id=propio.id, codigo="YA", creado_en=ahora))
    session.flush()
    payload = {"dry_run": True, "protocolo": "J2A-MC-GZVA", "visitas": [
        {"numberInProtocol": "YA", "visita_id": 10, "crossVersionId": 1526, "laboratorios": [{"path": "ref-1", "uploaded": "2026-11-01T10:00:00+00:00", "validated": False}]},
        {"numberInProtocol": "YA", "visita_id": 10, "crossVersionId": 1600, "laboratorios": [{"path": "ref-1", "uploaded": "2026-11-01T10:00:00+00:00", "validated": False}]},
    ]}
    informe = recibir_puente(session, uno.id, 1, payload)
    assert informe["discrepancias"][0]["motivo"] == "visita_con_dos_cruces"
    assert informe["relaciones_omitidas"][0]["motivo"] == "visita_con_dos_cruces"
    assert len(informe["referencias_visita"]) == 1
    ajeno_informe = recibir_puente(session, otro.id, 1, payload)
    assert ajeno_informe["coincidentes"] == []
    assert ajeno_informe["nuevos"] == ["YA"]


def test_la_visita_omitida_no_entra_y_revierte_la_carga():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo="82687-c", nombre="CEMEDIC", creado_en=ahora)
    session.add(centro)
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    session.add(Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="PRUEBA-UI", creado_en=ahora))
    session.flush()
    payload = {"dry_run": False, "protocolo": "J2A-MC-GZVA", "visitas": [{"numberInProtocol": "NUEVO", "visita_id": 7584, "crossVersionId": 1526, "laboratorios": [{"path": "ref-larga/" + ("x" * 80), "uploaded": "2026-11-01T10:00:00+00:00", "validated": False}]}]}
    with pytest.raises(HTTPException) as denegada:
        recibir_puente(session, centro.id, 1, payload)
    assert denegada.value.status_code == 409
    session.rollback()
    assert session.scalar(select(Participante).where(Participante.codigo == "NUEVO")) is None


def test_varias_evoluciones_conservan_autores_distintos_y_no_el_texto():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo="82687-evo", nombre="CEMEDIC", creado_en=ahora)
    otro = Centro(codigo="99999-evo", nombre="Otro", creado_en=ahora)
    session.add_all([centro, otro])
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    ajeno = Protocolo(centro_id=otro.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    session.add_all([protocolo, ajeno])
    session.flush()
    rol = Rol(codigo="investigador-evo", nombre="Investigador")
    medico = Usuario(nombre_para_mostrar="Médico de prueba", activo=True, creado_en=ahora)
    session.add_all([rol, medico])
    session.flush()
    session.add(Asignacion(usuario_id=medico.id, rol_id=rol.id, centro_id=centro.id, desde=ahora, creado_en=ahora))
    session.flush()
    visita = {"numberInProtocol": "P-EVO", "visita_id": 30, "crossVersionId": 1526, "laboratorios": [], "evoluciones": [
        {"id": 1, "visitId": 30, "created": "2026-11-01T10:00:00+00:00", "createdById": "autor-a", "modified": "2026-11-01T11:00:00+00:00", "modifiedById": "autor-a"},
        {"id": 2, "visitId": 30, "created": "2026-11-02T10:00:00+00:00", "createdById": "autor-b", "modified": "2026-11-02T10:00:00+00:00", "modifiedById": "autor-b"},
    ]}
    payload = {"dry_run": False, "protocolo": "J2A-MC-GZVA", "visitas": [visita]}
    primera = recibir_puente(session, centro.id, 1, payload)
    assert primera["evoluciones_nuevas"] == 2
    assert primera["alertas"] == 0
    autores = sorted(session.scalars(select(EvolucionOrigen.autor_origen).where(EvolucionOrigen.visita_externa == "30")))
    assert autores == ["autor-a", "autor-b"]
    assert session.scalars(select(CorrespondenciaUsuario.usuario_id)).all() == [None, None]
    segunda = recibir_puente(session, centro.id, 1, payload)
    assert segunda["evoluciones_nuevas"] == 0
    cambiada = dict(visita)
    cambiada["evoluciones"] = [dict(visita["evoluciones"][0], modifiedById="autor-c"), visita["evoluciones"][1]]
    recibir_puente(session, centro.id, 1, {"dry_run": False, "protocolo": "J2A-MC-GZVA", "visitas": [cambiada]})
    auditoria = session.scalar(select(EventoAuditoria).where(EventoAuditoria.accion == "autoria"))
    assert auditoria.despues["antes"]["modificado_por_origen"] == "autor-a"
    assert auditoria.despues["despues"]["modificado_por_origen"] == "autor-c"
    with pytest.raises(HTTPException):
        recibir_puente(session, centro.id, 1, {"dry_run": False, "protocolo": "J2A-MC-GZVA", "visitas": [{"numberInProtocol": "P-EVO", "visita_id": 30, "crossVersionId": 1526, "evoluciones": [{"id": 3, "text": "nota clínica", "created": "2026-11-03T10:00:00+00:00", "createdById": "autor-a"}]}]})
    vinculo = vincular_correspondencia(session, centro.id, 1, "autor-a", medico.id)
    assert vinculo.usuario_id == medico.id
    assert recibir_puente(session, otro.id, 1, payload)["evoluciones_nuevas"] == 2
    assert session.scalar(select(EvolucionOrigen).where(EvolucionOrigen.centro_id == otro.id, EvolucionOrigen.id_externo == "1")).autor_origen == "autor-a"


def test_la_carga_de_evoluciones_no_crea_participantes_si_el_conteo_no_cierra():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo="82687-solo", nombre="CEMEDIC", creado_en=ahora)
    session.add(centro)
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    session.add(Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="P-1", creado_en=ahora))
    session.flush()
    payload = {"solo_evoluciones": True, "dry_run": False, "protocolo": "J2A-MC-GZVA", "esperado": {"evoluciones": 2, "autores": 2}, "visitas": [{"numberInProtocol": "P-1", "visita_id": 30, "crossVersionId": 1526, "evoluciones": [
        {"id": 9, "visitId": 30, "created": "2026-11-01T10:00:00+00:00", "createdById": "autor-a", "modifiedById": "autor-a", "modified": "2026-11-01T10:00:00+00:00"},
        {"id": 10, "visitId": 30, "created": "2026-11-02T10:00:00+00:00", "createdById": "autor-b", "modifiedById": "autor-b", "modified": "2026-11-02T10:00:00+00:00", "text": "no"},
    ]}]}
    with pytest.raises(HTTPException):
        recibir_puente(session, centro.id, 1, payload)
    payload["visitas"][0]["evoluciones"][1].pop("text")
    primera = recibir_puente(session, centro.id, 1, payload)
    assert primera["evoluciones_nuevas"] == 2
    assert primera["medicos_asignados"] == 0
    assert session.scalar(select(CorrespondenciaUsuario.usuario_id).where(CorrespondenciaUsuario.centro_id == centro.id)) is None
    assert recibir_puente(session, centro.id, 1, payload)["evoluciones_nuevas"] == 0
    assert session.scalar(select(EvolucionOrigen).where(EvolucionOrigen.id_externo == "9")).cruce == "1526"


def test_la_sesion_del_endpoint_abre_sin_error_500():
    generador = sesion_clinica()
    sesion = next(generador)
    assert sesion.get_bind() is not None
    generador.close()
