from datetime import date, datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.clinical.llegada import deshacer, deshacer_paso, guardar_horario, horarios_del_dia, puede_cubrir, puede_marcar, registrar, registrar_paso
from app.clinical.models import LlegadaHistorial, PasoCita
from app.clinical.models import HorarioCambio, HorarioVisita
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
    assert primera["aviso"] == "Recibido · 11:05"
    assert una["creada"] is True and otra["creada"] is True and repetida["creada"] is False
    assert una["hora"] == "11:05" and otra["hora"] == "11:20" and una["usuario_id"] == 1
    assert paso["aviso"] == "Laboratorio realizado · 08:55"
    assert primera_hora["hora"] == "08:48" and corregida["hora"] == "08:50"
    # 3 marcas de laboratorio escriben horario canónico + 2 correcciones de Extracción
    assert cambios == 5
    assert puede_marcar({"coordinador"}, "iwrs") is True
    assert puede_marcar({"coordinador"}, "dispensada") is False
    assert puede_cubrir({"subinvestigador"}, "Pablo Puleio", "Olga Páez", {"Pablo Puleio", "Olga Páez"}) is True
    assert puede_cubrir({"coordinador"}, "Operador local", "Olga Páez", {"Olga Páez"}) is False
    assert [fila[0] for fila in historia] == ["marcada", "deshecha"]
    assert historia[0][1] == "11:05" and historia[1][2] == 2 and historia[1][1] == "12:05"
    assert len(pasos) == 1


def test_iwrs_marcar_deshacer_limpia_horario_de_paso():
    """Marcar → deshacer: elimina Contacto con IWRS vinculado al paso."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        momento = datetime(2026, 12, 9, 10, 15, tzinfo=timezone.utc)
        cita = "ficticio-iwrs-marcar"
        marcado = registrar_paso(session, 1, date(2099, 3, 1), cita, "iwrs", "FICTICIO", "FICTICIO · V1", 7, momento)
        fila = session.scalar(
            select(HorarioVisita).where(
                HorarioVisita.cita_id == cita,
                HorarioVisita.procedimiento == "Contacto con IWRS",
            )
        )
        assert fila is not None
        assert fila.origen == "paso" and fila.paso_cita_id == marcado["id"] and fila.hora == "10:15"
        # Horario ajeno / otro nombre no se toca.
        guardar_horario(session, 1, date(2099, 3, 1), cita, "IWRS manual SC", "09:40", 7, momento)
        guardar_horario(session, 1, date(2099, 3, 1), "ficticio-otra", "Contacto con IWRS", "09:50", 7, momento)
        deshecho = deshacer_paso(session, 1, date(2099, 3, 1), cita, "iwrs", 7, momento.replace(minute=30))
        session.commit()
        pasos = session.scalars(select(PasoCita).where(PasoCita.cita_id == cita, PasoCita.paso == "iwrs")).all()
        canonico = session.scalar(
            select(HorarioVisita).where(
                HorarioVisita.cita_id == cita,
                HorarioVisita.procedimiento == "Contacto con IWRS",
            )
        )
        horarios = {(h["cita_id"], h["procedimiento"], h["hora"]) for h in horarios_del_dia(session, 1, date(2099, 3, 1))}
    assert marcado["creada"] is True
    assert deshecho["deshecha"] is True and deshecho.get("horario_limpiado") == "Contacto con IWRS"
    assert pasos == []
    assert canonico is None
    assert ("ficticio-iwrs-marcar", "IWRS manual SC", "09:40") in horarios
    assert ("ficticio-otra", "Contacto con IWRS", "09:50") in horarios


def test_iwrs_marcar_editar_hora_deshacer_conserva_manual():
    """Marcar → editar hora (pasa a manual) → deshacer: conserva la hora."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        momento = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)
        cita = "ficticio-iwrs-editar"
        marcado = registrar_paso(session, 1, date(2099, 3, 2), cita, "iwrs", "FICTICIO", "FICTICIO · V2", 8, momento)
        editado = guardar_horario(
            session, 1, date(2099, 3, 2), cita, "Contacto con IWRS", "11:22", 8, momento.replace(minute=30)
        )
        fila = session.scalar(
            select(HorarioVisita).where(
                HorarioVisita.cita_id == cita,
                HorarioVisita.procedimiento == "Contacto con IWRS",
            )
        )
        assert editado["origen"] == "manual" and editado["hora"] == "11:22"
        assert fila is not None and fila.origen == "manual" and fila.paso_cita_id is None
        deshecho = deshacer_paso(session, 1, date(2099, 3, 2), cita, "iwrs", 8, momento.replace(hour=12))
        session.commit()
        queda = session.scalar(
            select(HorarioVisita).where(
                HorarioVisita.cita_id == cita,
                HorarioVisita.procedimiento == "Contacto con IWRS",
            )
        )
        pasos = session.scalars(select(PasoCita).where(PasoCita.cita_id == cita, PasoCita.paso == "iwrs")).all()
    assert marcado["creada"] is True
    assert deshecho["deshecha"] is True
    assert deshecho.get("horario_conservado") == "Contacto con IWRS"
    assert deshecho.get("horario_origen") == "manual"
    assert deshecho.get("horario") == "11:22"
    assert "horario_limpiado" not in deshecho
    assert pasos == []
    assert queda is not None and queda.hora == "11:22" and queda.origen == "manual"


def test_iwrs_volver_a_marcar_preserva_hora_manual():
    """Con hora manual pendiente, volver a marcar IWRS no sobrescribe la hora."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        momento = datetime(2026, 12, 9, 9, 0, tzinfo=timezone.utc)
        cita = "ficticio-iwrs-remarcar"
        registrar_paso(session, 1, date(2099, 3, 3), cita, "iwrs", "FICTICIO", "V3", 9, momento)
        guardar_horario(session, 1, date(2099, 3, 3), cita, "Contacto con IWRS", "08:45", 9, momento.replace(minute=10))
        deshacer_paso(session, 1, date(2099, 3, 3), cita, "iwrs", 9, momento.replace(minute=20))
        remarque = registrar_paso(
            session, 1, date(2099, 3, 3), cita, "iwrs", "FICTICIO", "V3", 9, momento.replace(hour=14)
        )
        session.commit()
        fila = session.scalar(
            select(HorarioVisita).where(
                HorarioVisita.cita_id == cita,
                HorarioVisita.procedimiento == "Contacto con IWRS",
            )
        )
        paso = session.scalar(select(PasoCita).where(PasoCita.cita_id == cita, PasoCita.paso == "iwrs"))
    assert remarque["creada"] is True
    assert remarque.get("horario_preservado") == "Contacto con IWRS"
    assert remarque.get("horario_origen") == "manual"
    assert fila is not None
    assert fila.hora == "08:45" and fila.origen == "manual" and fila.paso_cita_id is None
    assert paso is not None and paso.hora == "14:00"


def test_iwrs_legado_desconocido_se_conserva_al_deshacer():
    """Registros anteriores (origen NULL): al deshacer se conserva la hora."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        momento = datetime(2026, 12, 9, 11, 0, tzinfo=timezone.utc)
        cita = "ficticio-iwrs-legado"
        marcado = registrar_paso(session, 1, date(2099, 3, 4), cita, "iwrs", "FICTICIO", "V4", 10, momento)
        # Simula fila previa a la migración: origen desconocido.
        legado = session.scalar(
            select(HorarioVisita).where(
                HorarioVisita.cita_id == cita,
                HorarioVisita.procedimiento == "Contacto con IWRS",
            )
        )
        assert legado is not None
        legado.origen = None
        legado.paso_cita_id = None
        session.flush()
        deshecho = deshacer_paso(session, 1, date(2099, 3, 4), cita, "iwrs", 10, momento.replace(minute=40))
        session.commit()
        queda = session.scalar(
            select(HorarioVisita).where(
                HorarioVisita.cita_id == cita,
                HorarioVisita.procedimiento == "Contacto con IWRS",
            )
        )
        pasos = session.scalars(select(PasoCita).where(PasoCita.cita_id == cita, PasoCita.paso == "iwrs")).all()
        # Remarcar tampoco debe pisar el legado.
        remarque = registrar_paso(
            session, 1, date(2099, 3, 4), cita, "iwrs", "FICTICIO", "V4", 10, momento.replace(hour=16)
        )
        session.commit()
        sigue = session.scalar(
            select(HorarioVisita).where(
                HorarioVisita.cita_id == cita,
                HorarioVisita.procedimiento == "Contacto con IWRS",
            )
        )
    assert marcado["creada"] is True
    assert deshecho["deshecha"] is True
    assert deshecho.get("horario_conservado") == "Contacto con IWRS"
    assert deshecho.get("horario_origen") == "desconocido"
    assert deshecho.get("horario") == "11:00"
    assert pasos == []
    assert queda is not None and queda.hora == "11:00" and queda.origen is None
    assert remarque.get("horario_preservado") == "Contacto con IWRS"
    assert remarque.get("horario_origen") == "desconocido"
    assert sigue is not None and sigue.hora == "11:00" and sigue.origen is None


def test_guardar_alias_iwrs_normaliza_a_contacto():
    """El editor que manda «IWRS» escribe el canónico Contacto con IWRS como manual."""
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        momento = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
        cita = "ficticio-iwrs-alias"
        registrar_paso(session, 1, date(2099, 3, 5), cita, "iwrs", "FICTICIO", "V5", 11, momento)
        editado = guardar_horario(session, 1, date(2099, 3, 5), cita, "IWRS", "12:40", 11, momento)
        filas = [
            (fila.procedimiento, fila.hora, fila.origen)
            for fila in session.scalars(select(HorarioVisita).where(HorarioVisita.cita_id == cita)).all()
        ]
        session.commit()
    assert editado["procedimiento"] == "Contacto con IWRS"
    assert editado["origen"] == "manual" and editado["hora"] == "12:40"
    assert filas == [("Contacto con IWRS", "12:40", "manual")]
