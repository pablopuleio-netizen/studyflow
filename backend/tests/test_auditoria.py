from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clinical.auditoria import correspondencias, deteccion, guardar_correspondencia, historial, tablero
from app.clinical.models import Asignacion, Base, Centro, CorrespondenciaUsuario, EvolucionOrigen, Participante, Protocolo, ReferenciaExterna, Rol, Usuario

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def test_el_tablero_separa_medicos_y_centros_y_audita_el_cambio():
    session = Session(engine)
    ahora = datetime.now(timezone.utc)
    uno = Centro(codigo="aud-1", nombre="CEMEDIC", creado_en=ahora)
    otro = Centro(codigo="aud-2", nombre="Otro", creado_en=ahora)
    session.add_all([uno, otro])
    session.flush()
    protocolo = Protocolo(centro_id=uno.id, codigo="J2A-MC-GZVA", titulo="J2A-MC-GZVA", estado="borrador", creado_en=ahora)
    session.add(protocolo)
    session.flush()
    participante = Participante(centro_id=uno.id, protocolo_id=protocolo.id, codigo="P-1", creado_en=ahora)
    rol_coord = Rol(codigo="coordinador", nombre="Coordinador")
    rol_med = Rol(codigo="subinvestigador", nombre="Sub-investigador")
    session.add_all([participante, rol_coord, rol_med])
    session.flush()
    coord = Usuario(nombre_para_mostrar="Coord", activo=True, creado_en=ahora)
    medico = Usuario(nombre_para_mostrar="Médico A", activo=True, creado_en=ahora)
    ajeno = Usuario(nombre_para_mostrar="Médico B", activo=True, creado_en=ahora)
    session.add_all([coord, medico, ajeno])
    session.flush()
    session.add_all([
        Asignacion(usuario_id=coord.id, rol_id=rol_coord.id, centro_id=uno.id, desde=ahora, creado_en=ahora),
        Asignacion(usuario_id=medico.id, rol_id=rol_med.id, centro_id=uno.id, desde=ahora, creado_en=ahora),
        Asignacion(usuario_id=ajeno.id, rol_id=rol_med.id, centro_id=otro.id, desde=ahora, creado_en=ahora),
    ])
    session.add_all([
        EvolucionOrigen(centro_id=uno.id, protocolo_id=protocolo.id, participante_id=participante.id, sistema="alpha", id_externo="1", visita_externa="10", cruce="1526", creado_en=ahora, autor_origen="autor-a"),
        EvolucionOrigen(centro_id=uno.id, protocolo_id=protocolo.id, participante_id=participante.id, sistema="alpha", id_externo="2", visita_externa="11", cruce="1547", creado_en=ahora, autor_origen="autor-b"),
        CorrespondenciaUsuario(centro_id=uno.id, sistema="alpha", id_externo="autor-a", usuario_id=None, creado_en=ahora),
        CorrespondenciaUsuario(centro_id=uno.id, sistema="alpha", id_externo="autor-b", usuario_id=None, creado_en=ahora),
    ])
    session.flush()
    with pytest.raises(HTTPException) as denegado:
        guardar_correspondencia(session, uno.id, medico.id, "autor-a", medico.id)
    assert denegado.value.status_code == 403
    with pytest.raises(HTTPException):
        guardar_correspondencia(session, uno.id, coord.id, "autor-a", ajeno.id)
    guardar_correspondencia(session, uno.id, coord.id, "autor-a", medico.id)
    propio = tablero(session, uno.id, medico.id)
    assert propio["alcance"] == "propio"
    assert [fila["evolucion_id"] for fila in propio["evoluciones"]] == ["1"]
    assert propio["visitas_pendientes"] == []
    general = tablero(session, uno.id, coord.id)
    assert general["visitas_pendientes"] == ["11"]
    assert tablero(session, otro.id, ajeno.id)["evoluciones"] == []
    otro_medico = Usuario(nombre_para_mostrar="Médico C", activo=True, creado_en=ahora)
    session.add(otro_medico)
    session.flush()
    session.add(Asignacion(usuario_id=otro_medico.id, rol_id=rol_med.id, centro_id=uno.id, desde=ahora, creado_en=ahora))
    session.flush()
    guardar_correspondencia(session, uno.id, coord.id, "autor-a", otro_medico.id)
    assert historial(session, uno.id, "autor-a")[0]["antes"] is None
    assert historial(session, uno.id, "autor-a")[1]["antes"] == medico.id
    assert correspondencias(session, uno.id)["autores"][0]["evoluciones"] >= 0
    assert tablero(session, uno.id, medico.id)["evoluciones"] == []
    assert all(control["disponible"] is False for control in tablero(session, uno.id, coord.id)["controles"].values())
    session.add(ReferenciaExterna(centro_id=uno.id, protocolo_id=protocolo.id, sistema="alpha", tipo="visita", id_externo="11", alcance="1547", entidad="participante", entidad_id=participante.id, creado_en=ahora))
    session.add(EvolucionOrigen(centro_id=uno.id, protocolo_id=protocolo.id, participante_id=participante.id, sistema="alpha", id_externo="3", visita_externa="11", cruce="1547", creado_en=ahora, modificado_en=ahora.replace(year=ahora.year - 1), autor_origen="autor-b"))
    session.flush()
    lectura = deteccion(session, uno.id, coord.id)
    assert next(item for item in lectura["confirmados"] if item["control"] == "evolucion_fecha")["visitas"] == ["11"]
    assert lectura["advertencias"] == []
    assert {item["control"] for item in lectura["no_disponibles"]} == {"obligatorios", "horarios", "ventana", "formularios", "laboratorios"}
