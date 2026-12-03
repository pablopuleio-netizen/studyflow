from datetime import date, datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.llegada import deshacer, guardar_horario, puede_cubrir, puede_marcar, registrar, registrar_paso
from app.clinical.models import LlegadaHistorial, PasoCita
from app.clinical.models import HorarioCambio
from app.clinical.models import Base


def test_una_llegada_por_paciente_y_dia():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        momento = datetime(2026, 1, 2, 11, 5, tzinfo=timezone.utc)
        primera = registrar(session, 1, date(2099, 1, 1), "perez ana", "PEREZ ANA", momento)
        segunda = registrar(session, 1, date(2099, 1, 1), "perez ana", "PEREZ ANA", momento.replace(minute=40))
        una = registrar_paso(session, 1, date(2099, 1, 1), "f-1", "laboratorio", "PEREZ ANA", "FICTICIO · V1", 1, momento)
        otra = registrar_paso(session, 1, date(2099, 1, 1), "f-2", "laboratorio", "PEREZ ANA", "FICTICIO · V2", 1, momento.replace(minute=20))
        repetida = registrar_paso(session, 1, date(2099, 1, 1), "f-1", "laboratorio", "PEREZ ANA", "FICTICIO · V1", 1, momento.replace(minute=30))
        paso = registrar_paso(session, 1, date(2099, 1, 1), "f-9", "laboratorio", "PEREZ ANA", "V9", 1, momento, "08:55")
        primera_hora = guardar_horario(session, 1, date(2099, 1, 1), "f-1", "Extracción", "08:48", 1, momento)
        corregida = guardar_horario(session, 1, date(2099, 1, 1), "f-1", "Extracción", "08:50", 1, momento)
        cambios = len(session.scalars(select(HorarioCambio)).all())
        deshacer(session, 1, date(2099, 1, 1), "perez ana", 2, momento.replace(hour=12))
        historia = [(fila.accion, fila.hora, fila.usuario_id) for fila in session.scalars(select(LlegadaHistorial).where(LlegadaHistorial.paciente == "perez ana"))]
        pasos = session.scalars(select(PasoCita).where(PasoCita.cita_id == "f-1")).all()
        session.commit()
    assert primera["creada"] is True
    assert segunda["creada"] is False
    assert primera["hora"] == segunda["hora"] == "11:05"
    assert primera["aviso"] == "Recepcionado · 11:05"
    assert una["creada"] is True and otra["creada"] is True and repetida["creada"] is False
    assert una["hora"] == "11:05" and otra["hora"] == "11:20" and una["usuario_id"] == 1
    assert paso["aviso"] == "Pasó por Laboratorio · 08:55"
    assert primera_hora["hora"] == "08:48" and corregida["hora"] == "08:50"
    assert cambios == 2
    assert puede_marcar({"coordinador"}, "iwrs") is True
    assert puede_marcar({"coordinador"}, "dispensada") is False
    assert puede_cubrir({"subinvestigador"}, "Pablo Puleio", "Olga Páez", {"Pablo Puleio", "Olga Páez"}) is True
    assert puede_cubrir({"coordinador"}, "Operador local", "Olga Páez", {"Olga Páez"}) is False
    assert [fila[0] for fila in historia] == ["marcada", "deshecha"]
    assert historia[0][1] == "11:05" and historia[1][2] == 2 and historia[1][1] == "12:05"
    assert len(pasos) == 1
