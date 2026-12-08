"""Jornada W72 + Extensión V1: vínculo estable e ID de extensión pendiente."""

from datetime import date, datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.calendar.models import RawCalendarEvent
from app.calendar.normalizer import planificar_jornada_maritime2
from app.clinical.jornada import aplicar_vinculos_a_visitas, completar_id_extension, confirmar_jornada
from app.clinical.models import Base, Centro, JornadaVinculo
from app.models import Visit


def _visit(**kwargs) -> Visit:
    base = dict(
        id="cal|evt",
        date=date(2026, 12, 15),
        protocol="MARITIME -2/184",
        participant_id="18410009999",
        participant_name="JUAN PEREZ",
        visit="W72 · Cierre",
        physician="Pablo Puleio",
        modality="No definida",
        status="No lista para imprimir",
        window_status="",
        calendar_source="MARITIME -2/184",
        procedures=[],
        alerts=[],
        jornada_id="cal|evt",
        jornada_orden=0,
    )
    base.update(kwargs)
    return Visit(**base)


def test_planificar_jornada_estable_no_cambia_sufijos():
    plan_a = planificar_jornada_maritime2(
        "MARITIME 2 18410009999 JUAN PEREZ W72 + V1 de extensión PABLO",
        "",
        "MARITIME -2/184",
    )
    plan_b = planificar_jornada_maritime2(
        "MARITIME 2 18410009999 JUAN PEREZ W72 + V1 de extensión PABLO",
        "relectura Calendar",
        "MARITIME -2/184",
    )
    assert plan_a is not None and plan_b is not None
    assert [p["sufijo"] for p in plan_a] == [p["sufijo"] for p in plan_b] == ["#W72-cierre", "#EXT-V1"]


def test_aplicar_vinculos_conserva_id_extension_tras_reimport():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        cierre = _visit(id="cal|evt#W72-cierre", visit="W72 · Cierre", jornada_orden=0, participant_id="18410009999")
        inicio = _visit(
            id="cal|evt#EXT-V1",
            visit="Extensión · V1 · Inicio",
            jornada_orden=1,
            participant_id="",
            identifier_status="pendiente_extension",
        )
        aplicar_vinculos_a_visitas(session, centro.id, "2026-12-15", [cierre, inicio])
        session.commit()
        completar_id_extension(session, centro.id, 1, "cal|evt", "EXT-8888")
        session.commit()

        # Reimportación: Calendar vuelve a traer extensión sin ID.
        cierre2 = _visit(id="cal|evt#W72-cierre", visit="W72 · Cierre", jornada_orden=0, participant_id="18410009999")
        inicio2 = _visit(
            id="cal|evt#EXT-V1",
            visit="Extensión · V1 · Inicio",
            jornada_orden=1,
            participant_id="",
            identifier_status="pendiente_extension",
        )
        aplicar_vinculos_a_visitas(session, centro.id, "2026-12-15", [cierre2, inicio2])
        session.commit()

        assert cierre2.participant_id == "18410009999"
        assert inicio2.participant_id == "EXT-8888"
        assert inicio2.identifier_status == "confirmado"
        filas = session.query(JornadaVinculo).all()
        assert len(filas) == 1
        assert filas[0].participante_extension == "EXT-8888"
        assert filas[0].cita_cierre_id.endswith("#W72-cierre")
        assert filas[0].cita_inicio_id.endswith("#EXT-V1")


def test_confirmar_jornada_permite_abrir_con_extension_pendiente():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        centro = Centro(codigo="82687", nombre="CEMEDIC", creado_en=ahora)
        session.add(centro)
        session.flush()
        resultado = confirmar_jornada(
            session,
            centro.id,
            1,
            "cal|evt",
            "2026-12-15",
            "cal|evt#W72-cierre",
            "cal|evt#EXT-V1",
            participante_cierre="18410009999",
            participante_extension="",
        )
        assert resultado["confirmada"] is True
        assert resultado["extension_pendiente"] is True
        assert resultado["participante_cierre"] == "18410009999"
