from app.calendar.models import RawCalendarEvent
from app.calendar.normalizer import extract_logistics, normalize_event
from datetime import datetime


def _event(summary: str) -> RawCalendarEvent:
    return RawCalendarEvent(
        calendar_id="cal-demo",
        calendar_name="ESTUDIO FICTICIO",
        event_id="evt-demo",
        summary=summary,
        description="",
        start=datetime(2026, 11, 19, 9, 0),
        end=datetime(2026, 11, 19, 9, 30),
        updated="2026-11-19T10:00:00Z",
    )


def test_remis_values_are_not_inferred():
    assert extract_logistics("Participante demostración V2 GABI REMIS")["remis"] == "si"
    assert extract_logistics("Participante demostración V2 GABI SIN REMIS")["remis"] == "no"
    assert extract_logistics("Participante demostración V2 GABI NO REMIS")["remis"] == "no"
    assert extract_logistics("Participante demostración V2 GABI")["remis"] == "no_informado"


def test_medical_view_hides_phone_address_and_limits_remis_wording():
    visit = normalize_event(_event("Participante demostración V2 GABI TELEFONICA REMIS tel 11 4444 0101 Calle Falsa 123"))
    medical = " ".join([visit.nombre, visit.visita, visit.observaciones_operativas, *visit.alertas, visit.modalidad_protocolar])
    assert "4444" not in medical
    assert "Calle" not in medical
    assert "Falsa" not in medical
    assert any(alert == "Alerta operativa: verificar coordinación de traslado." for alert in visit.alertas)
    assert visit.modalidad_operativa == "Telefónica"
    assert visit.modalidad_protocolar == "Sin matriz validada"
    assert visit.lista_para_imprimir is False


def test_calendar_indications_stay_visible_and_out_of_procedures():
    from app.calendar.normalizer import calendar_indications

    text = "Participante demostración V2 GABI hemograma hepatograma potasio TFGe ECG peso RECONSENTIR retest RANDO Calle Falsa 123 tel 11 4444 0101"
    labels = calendar_indications(text)
    visit = normalize_event(_event(text))
    assert "Hemograma" in labels and "Reconsentimiento" in labels and "TFGe/EGFR" in labels
    assert "4444" not in " ".join(labels)
    assert "Calle" not in " ".join(labels)
    assert visit.lista_para_imprimir is False
    assert "Hemograma" not in visit.nombre
    raw = "Participante demostración V2 GABI Calle Falsa 123 tel 11 4444 0101"
    logistics = extract_logistics(raw)
    medical = normalize_event(_event(raw))
    assert "4444" in logistics["telefono"]
    assert "Calle Falsa 123" in logistics["domicilio"]
    assert "4444" not in medical.nombre
    assert "Calle" not in medical.nombre
    assert logistics["remis"] == "no_informado"
    assert "4444" not in medical.model_dump_json(exclude={"raw_summary"})
