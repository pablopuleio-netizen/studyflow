from datetime import date, datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clinical.archivos import registrar_papel
from app.clinical.models import Base, Centro, Participante, Protocolo, VisitaEjecucion

engine = create_engine("sqlite://")
Base.metadata.create_all(engine)


def _visita(session, codigo="C-PAPEL"):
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
    visita = VisitaEjecucion(
        centro_id=centro.id,
        participante_id=participante.id,
        matriz_version_id=1,
        estado="borrador",
        definicion={"formularios": [{"orden": 1, "titulo": "Consentimiento", "campos": [{"clave": "firma", "tipo": "FileUploadField", "orden": 1, "campos": []}]}]},
        creado_en=ahora,
    )
    session.add(visita)
    session.flush()
    return visita


def test_el_papel_no_queda_recibido_ni_verificado_solo():
    session = Session(engine)
    visita = _visita(session)
    fila = registrar_papel(session, visita, 7, "firma", False, None, False, "")
    assert fila.recibido is False
    assert fila.verificado is False
    assert fila.ubicacion is None
    assert fila.tamano is None
    assert fila.participante_id == visita.participante_id
    assert fila.formulario_orden == 1
    marcado = registrar_papel(session, visita, 7, "firma", True, date(2026, 11, 28), True, "copia en papel")
    assert marcado.id == fila.id
    assert marcado.recibido is True
    assert marcado.verificado is True
    assert marcado.responsable_id == 7
    visita.estado = "completa"
    with pytest.raises(HTTPException) as cerrada:
        registrar_papel(session, visita, 7, "firma", False, None, False, "")
    assert cerrada.value.status_code == 409
