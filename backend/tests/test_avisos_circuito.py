from datetime import date, datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.clinical.avisos import del_dia_para_roles, emitir
from app.clinical.llegada import registrar, registrar_paso
from app.clinical.models import Base


def test_avisos_llegada_e_idempotencia():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        momento = datetime(2026, 1, 2, 11, 5, tzinfo=timezone.utc)
        registrar(
            session,
            1,
            date(2099, 1, 1),
            "perez ana",
            "PEREZ ANA",
            momento,
            usuario_id=1,
            citas=[{"cita_id": "f-1", "protocolo": "P", "visita": "V1"}],
        )
        registrar(
            session,
            1,
            date(2099, 1, 1),
            "perez ana",
            "PEREZ ANA",
            momento.replace(minute=40),
            usuario_id=1,
            citas=[{"cita_id": "f-1", "protocolo": "P", "visita": "V1"}],
        )
        registrar_paso(session, 1, date(2099, 1, 1), "f-1", "laboratorio", "PEREZ ANA", "P · V1", 1, momento, protocolo="P", visita="V1")
        registrar_paso(session, 1, date(2099, 1, 1), "f-1", "laboratorio", "PEREZ ANA", "P · V1", 1, momento.replace(minute=20), protocolo="P", visita="V1")
        emitir(session, 1, date(2099, 1, 1), "consulta_fin", 2, cita_id="f-1", nombre="PEREZ ANA", ahora=momento)
        emitir(session, 1, date(2099, 1, 1), "consulta_fin", 2, cita_id="f-1", nombre="PEREZ ANA", ahora=momento)
        medicos = del_dia_para_roles(session, 1, date(2099, 1, 1), {"subinvestigador"})
        lab = del_dia_para_roles(session, 1, date(2099, 1, 1), {"laboratorio"})
        coord = del_dia_para_roles(session, 1, date(2099, 1, 1), {"coordinador"})
        session.commit()
    assert {aviso["texto"] for aviso in medicos} >= {"Paciente recibido", "Laboratorio realizado"}
    assert {aviso["texto"] for aviso in lab} >= {"Paciente recibido", "Atención médica finalizada"}
    assert {aviso["texto"] for aviso in coord} >= {"Paciente recibido", "Laboratorio realizado", "Atención médica finalizada"}
    assert sum(1 for aviso in lab if aviso["texto"] == "Atención médica finalizada") == 1
    assert sum(1 for aviso in medicos if aviso["texto"] == "Laboratorio realizado") == 1
