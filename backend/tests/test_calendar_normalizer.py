from datetime import datetime

import pytest

from app.calendar.models import RawCalendarEvent
from app.calendar.normalizer import normalize_event, operational_sort_key


def _event(calendar_id: str, calendar_name: str, summary: str, **overrides) -> RawCalendarEvent:
    payload = {
        "calendar_id": calendar_id,
        "calendar_name": calendar_name,
        "event_id": f"evt-{calendar_id}",
        "summary": summary,
        "description": "",
        "start": datetime(2026, 11, 19, 8, 30),
        "end": datetime(2026, 11, 19, 9, 0),
    }
    payload.update(overrides)
    return RawCalendarEvent(**payload)


def test_alphanumeric_id_is_not_confirmed_and_title_is_split():
    visit = normalize_event(_event("cal-demo", "CHAGAS", "DEMO100-001 Participante demostración V12A GABI presencial"))
    assert visit.participante_id == "DEMO100-001"
    assert visit.identificador_estado == "alfanumerico"
    assert visit.identificador_confirmado is False
    assert visit.nombre == "Participante demostración"
    assert visit.visita == "V12A"
    assert visit.medico == "Gabriela Gatto"
    assert visit.modalidad_operativa == "Presencial"
    assert visit.modalidad_protocolar == "Sin matriz validada"
    assert visit.lista_para_imprimir is False
    assert visit.raw_summary != visit.nombre


def test_continuous_number_is_candidate_not_a_phone():
    visit = normalize_event(_event("cal-chagas", "CHAGAS", "1002014 Participante demostración Visita 2 FACU"))
    assert visit.participante_id == "1002014"
    assert visit.identificador_estado == "candidato"
    assert visit.identificador_confirmado is False
    assert any("Identificador candidato" in alert for alert in visit.alertas)
    assert visit.medico == "Facundo Lombardi"
    assert visit.visita == "V2"


def test_phone_with_separators_is_not_an_identifier():
    visit = normalize_event(_event("cal-demo", "CHAGAS", "Participante demostración tel 11 5555 0101 V2 PABLO"))
    assert visit.participante_id == ""
    assert "5555" not in visit.nombre
    assert visit.medico == "Pablo Puleio"


def test_dos_eventos_y_dos_visitas_explicitas():
    from app.calendar.normalizer import planificar_visitas

    una, nota = planificar_visitas("GZPL 10707 V18 PABLO", "")
    assert una == ["V18"] and nota == ""
    dos, nota = planificar_visitas("GZPL 10707 V18 y V801 PABLO", "")
    assert dos == ["V18", "V801"] and nota == ""
    recordada, nota = planificar_visitas("GZPL 10707 V18 PABLO recordatorio V801", "")
    assert recordada == ["V18"] and "recordatorio" in nota
    ambigua, nota = planificar_visitas("GZPL 10707 V18 PABLO", "también figura V801")
    assert ambigua == ["V18"] and "además" in nota


def test_closed_physician_list_and_missing_marker():
    assert normalize_event(_event("cal-demo", "CHAGAS", "DEMO100-002 Participante demostración V2 GABY")).medico == "Gabriela Gatto"
    assert normalize_event(_event("cal-demo", "CHAGAS", "DEMO100-003 Participante demostración V2")).medico == ""
    assert normalize_event(_event("cal-demo", "CHAGAS", "GPIJ (Gabriela) V21")).medico == "Gabriela Gatto"
    assert normalize_event(_event("cal-demo", "CHAGAS", "GZPW (YUFRA) V4")).medico == "Analía Yufra"
    assert normalize_event(_event("cal-demo", "CHAGAS", "MK (olga) V13")).medico == "Olga Páez"
    assert normalize_event(_event("cal-demo", "CHAGAS", "PROTO (Gabriela) (Olga) V1")).medico == "Gabriela Gatto · Olga Páez"
    assert normalize_event(_event("cal-demo", "CHAGAS", "NN (DELUCCHI) V7")).medico == "Alejandro Delucchi"
    assert normalize_event(_event("cal-demo", "CHAGAS", "NN (LU) V8")).medico == "Luciana Castillo"
    assert normalize_event(_event("cal-demo", "CHAGAS", "NN (Belén) V1")).medico == "Belén López"


def test_telephone_marker_and_remis_do_not_become_in_person():
    visit = normalize_event(_event("cal-demo", "CHAGAS", "DEMO100-004 Participante demostración V8 GABI TELEFONICA REMIS"))
    assert visit.modalidad_operativa == "Telefónica"
    assert visit.modalidad_protocolar == "Sin matriz validada"
    assert any("verificar coordinación de traslado" in alert for alert in visit.alertas)
    assert not any("teléfono" in alert.lower() or "domicilio" in alert.lower() for alert in visit.alertas)
    assert any("no hay matriz validada" in alert for alert in visit.alertas)


def test_operational_words_do_not_create_procedures():
    visit = normalize_event(
        _event(
            "cal-demo",
            "CHAGAS",
            "DEMO100-005 Participante demostración V2 GABI presencial hemograma hepatograma EGFR cortisol muestras RANDO",
            description="retest libre",
        )
    )
    assert "procedures" not in visit.model_dump()
    assert "hemograma" in visit.observaciones_operativas.lower()
    assert "rando" in visit.observaciones_operativas.lower()
    assert "retest" in visit.observaciones_operativas.lower()
    assert "hemograma" not in visit.nombre.lower()


def test_priority_alerts_and_no_invented_visit_for_retest():
    visit = normalize_event(_event("cal-demo", "CHAGAS", "DEMO100-006 Participante demostración retest FALLAR DISCONTINUAR RECONSENTIR"))
    assert not visit.visita.upper().startswith("V")
    assert "retest" in visit.visita.lower()
    assert any("FALLAR" in alert for alert in visit.alertas)
    assert any("DISCONTINUAR" in alert for alert in visit.alertas)
    assert any("RECONSENTIR" in alert for alert in visit.alertas)
    assert any("No se asigna una visita" in alert for alert in visit.alertas)


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        ("DEMO100-007 Participante demostración V2 GABI", "V2"),
        ("DEMO100-008 Participante demostración V8 GABI", "V8"),
        ("DEMO100-009 Participante demostración V12A GABI", "V12A"),
        ("DEMO100-010 Participante demostración Visita 2 GABI", "V2"),
        ("DEMO100-011 Participante demostración Mes 12 GABI", "Mes 12"),
        ("DEMO100-012 Participante demostración Día 85 GABI", "Día 85"),
        ("DEMO100-013 Participante demostración Semana 64 GABI", "Semana 64"),
        ("DEMO100-021 Participante demostración MES 6 RAMA ABIERTA", "Mes 6 / Rama abierta"),
        ("DEMO100-022 Participante demostración Mes 8", "Mes 8"),
    ],
)
def test_visit_formats(summary, expected):
    visita = normalize_event(_event("cal-demo", "CHAGAS", summary))
    assert visita.visita == expected
    assert "rama" not in visita.nombre.casefold()


def test_distinct_easi_codes_do_not_inherit_another_matrix():
    first = normalize_event(_event("cal-easi-18", "EASI 1378-0018", "DEMO100-014 Participante demostración V2 GABI"))
    second = normalize_event(_event("cal-easi-23", "EASI 1378-0023", "DEMO100-015 Participante demostración V2 GABI"))
    assert first.protocolo == "EASI 1378-0018"
    assert second.protocolo == "EASI 1378-0023"
    assert first.matriz_vinculada is False
    assert second.matriz_vinculada is False
    assert any("Matriz protocolar no vinculada" in alert for alert in first.alertas)


def test_maritime_eleven_digit_candidate_week_and_address_are_separated():
    visit = normalize_event(
        _event(
            "cal-maritime",
            "MARITIME",
            "Participante demostración 12345678901 WEEK64 Calle Falsa 123 tel 11 4444 0101 GABI",
        )
    )
    assert visit.participante_id == "12345678901"
    assert visit.identificador_estado == "candidato_11_12"
    assert visit.identificador_confirmado is False
    assert visit.visita == "Semana 64"
    assert "Calle" not in visit.nombre
    assert "4444" not in visit.nombre
    assert "12345678901" not in visit.nombre
    assert visit.lista_para_imprimir is False


def test_solo_lab_does_not_invent_a_visit():
    visit = normalize_event(_event("cal-demo", "CHAGAS", "Participante demostración SOLO LABO GABI"))
    assert visit.visita == "Actividad operativa: laboratorio — pendiente de validar"
    assert not visit.visita.startswith("V")
    assert visit.tipo_operativo.startswith("Actividad operativa: laboratorio")


def test_same_participant_keeps_two_activities_on_the_same_day():
    first = normalize_event(_event("cal-demo", "CHAGAS", "DEMO100-030 Participante demostración V2 GABI", event_id="a"))
    second = normalize_event(_event("cal-demo", "CHAGAS", "DEMO100-030 Participante demostración SOLO LABO GABI", event_id="b"))
    assert first.participante_id == second.participante_id
    assert first.visita != second.visita
    assert [first.raw_summary, second.raw_summary]
    early = normalize_event(_event("cal-b", "ZENITH", "DEMO100-016 Participante demostración V3 FACU", start=datetime(2026, 11, 19, 7, 0)))
    late = normalize_event(_event("cal-a", "CHAGAS", "DEMO100-017 Participante demostración V10 GABI", start=datetime(2026, 11, 19, 19, 0)))
    ordered = sorted([early, late], key=operational_sort_key)
    assert [item.medico for item in ordered] == ["Facundo Lombardi", "Gabriela Gatto"]
    from app.calendar.google_client import _clave_evento
    assert _clave_evento("cal|evt-1") != _clave_evento("cal|evt-2")
    assert _clave_evento("cal|evt-1#V801") == "cal|evt-1"
