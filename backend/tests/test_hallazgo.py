from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.clinical.auditoria import revisar_hallazgo, supervision, verificar_simulada
from app.clinical.auditoria import _vista_hallazgos
from app.clinical.models import Asignacion, Base, CampoOperativo, Centro, CorrespondenciaUsuario, EvolucionOrigen, HallazgoOperativo, LecturaOperativa, Participante, Protocolo, Rol, Usuario, VisitaOperativa
from app.clinical.reglas import FIN_CONSENTIMIENTO, VITAL

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def test_un_medico_no_ve_hallazgos_de_otro_y_el_pi_ve_el_protocolo():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    centro = Centro(codigo="hall-1", nombre="CEMEDIC", creado_en=ahora)
    session.add(centro)
    session.flush()
    protocolo = Protocolo(centro_id=centro.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    participante = Participante(centro_id=centro.id, protocolo_id=protocolo.id, codigo="P-1", creado_en=ahora)
    rol_pi = Rol(codigo="investigador", nombre="Investigador")
    rol_med = Rol(codigo="subinvestigador", nombre="Sub-investigador")
    session.add_all([participante, rol_pi, rol_med])
    session.flush()
    pi = Usuario(nombre_para_mostrar="PI", activo=True, creado_en=ahora)
    uno = Usuario(nombre_para_mostrar="Médico 1", activo=True, creado_en=ahora)
    dos = Usuario(nombre_para_mostrar="Médico 2", activo=True, creado_en=ahora)
    session.add_all([pi, uno, dos])
    session.flush()
    session.add_all([
        Asignacion(usuario_id=pi.id, rol_id=rol_pi.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        Asignacion(usuario_id=uno.id, rol_id=rol_med.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        Asignacion(usuario_id=dos.id, rol_id=rol_med.id, centro_id=centro.id, desde=ahora, creado_en=ahora),
        LecturaOperativa(centro_id=centro.id, protocolo_id=protocolo.id, leido_en=ahora, actor_id=pi.id, visitas=2),
        VisitaOperativa(centro_id=centro.id, protocolo_id=protocolo.id, participante_id=participante.id, visita_externa="10", cruce="1", fecha=None, significado_fecha="no_confirmado"),
        VisitaOperativa(centro_id=centro.id, protocolo_id=protocolo.id, participante_id=participante.id, visita_externa="11", cruce="1", fecha=None, significado_fecha="no_confirmado"),
        CampoOperativo(centro_id=centro.id, protocolo_id=protocolo.id, visita_externa="10", formulario="f", clave=FIN_CONSENTIMIENTO, clase="horario", obligatorio=False, vacio=False, hora="14:30:00"),
        CampoOperativo(centro_id=centro.id, protocolo_id=protocolo.id, visita_externa="10", formulario="f", clave=VITAL, clase="horario", obligatorio=False, vacio=False, hora="14:02:00"),
        CampoOperativo(centro_id=centro.id, protocolo_id=protocolo.id, visita_externa="11", formulario="f", clave=FIN_CONSENTIMIENTO, clase="horario", obligatorio=False, vacio=False, hora="13:00:00"),
        CampoOperativo(centro_id=centro.id, protocolo_id=protocolo.id, visita_externa="11", formulario="f", clave=VITAL, clase="horario", obligatorio=False, vacio=False, hora="12:00:00"),
        EvolucionOrigen(centro_id=centro.id, protocolo_id=protocolo.id, participante_id=participante.id, sistema="alpha", id_externo="1", visita_externa="10", cruce="1", creado_en=ahora, autor_origen="autor-a"),
        EvolucionOrigen(centro_id=centro.id, protocolo_id=protocolo.id, participante_id=participante.id, sistema="alpha", id_externo="2", visita_externa="10", cruce="1", creado_en=ahora, autor_origen="autor-b"),
        EvolucionOrigen(centro_id=centro.id, protocolo_id=protocolo.id, participante_id=participante.id, sistema="alpha", id_externo="3", visita_externa="11", cruce="1", creado_en=ahora, autor_origen="autor-b"),
        CorrespondenciaUsuario(centro_id=centro.id, sistema="alpha", id_externo="autor-a", usuario_id=uno.id, creado_en=ahora),
        CorrespondenciaUsuario(centro_id=centro.id, sistema="alpha", id_externo="autor-b", usuario_id=dos.id, creado_en=ahora),
    ])
    session.flush()
    del_uno = {item["visita"] for item in _vista_hallazgos(session, centro.id, uno.id, False)}
    del_dos = {item["visita"] for item in _vista_hallazgos(session, centro.id, dos.id, False)}
    del_pi = {item["visita"] for item in _vista_hallazgos(session, centro.id, pi.id, True)}
    assert del_uno == {"10"}
    assert del_dos == {"10", "11"}
    assert del_pi == {"10", "11"}
    panel = supervision(session, centro.id, pi.id)
    assert panel["protocolos"][0]["errores_confirmados"] == 0
    assert panel["protocolos"][0]["por_medico"][str(uno.id)] >= 1
    assert panel["protocolos"][0]["por_medico"][str(dos.id)] >= 1
    hallazgo = next(item for item in _vista_hallazgos(session, centro.id, uno.id, False) if item["visita"] == "10")
    with pytest.raises(HTTPException) as denegado:
        revisar_hallazgo(session, centro.id, uno.id, hallazgo["id"], "corregido", "")
    assert denegado.value.status_code == 409
    revisado = revisar_hallazgo(session, centro.id, uno.id, hallazgo["id"], "justificado", "el horario corresponde a la misma visita")
    assert revisado["estado"] == "justificado"
    assert revisado["revisado_por"] == uno.id
    with pytest.raises(HTTPException):
        revisar_hallazgo(session, centro.id, uno.id, next(item["id"] for item in _vista_hallazgos(session, centro.id, dos.id, False) if item["visita"] == "11"), "revisado", "")
    paquete = {"dry_run": True, "visitas": [{"visita_id": "10", "fecha": "2026-01-15", "dias": {FIN_CONSENTIMIENTO: "2026-01-15", VITAL: "2026-01-15"}, "visibilidad": [{"clave": "a", "estado": "oculto"}, {"clave": "b", "estado": "incompleto"}]}]}
    antes = session.scalar(select(func.count()).select_from(HallazgoOperativo))
    primero = verificar_simulada(session, centro.id, paquete)
    segundo = verificar_simulada(session, centro.id, paquete)
    assert primero == segundo
    assert primero["solo_lectura"] is True
    assert primero["descartados"] == 1 and primero["confirmados"] == 1
    assert session.scalar(select(func.count()).select_from(HallazgoOperativo)) == antes
    with pytest.raises(HTTPException) as real:
        verificar_simulada(session, centro.id, {"dry_run": False, "visitas": []})
    assert real.value.status_code == 409
