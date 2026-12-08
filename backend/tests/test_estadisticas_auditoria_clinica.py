from datetime import datetime, timezone

from app.clinical.auditoria_clinica import hallazgos
from app.clinical.estadisticas import series
from app.clinical.historico import importar_capturas
from app.clinical.models import Centro
from tests.test_formularios import _session


def _centro():
    session = _session()
    session.add(Centro(codigo="C-EA", nombre="Centro", creado_en=datetime.now(timezone.utc)))
    session.commit()
    return session, session.query(Centro).one().id


def _paquete(visita, visita_id, fecha, peso, sistolica, hora_pa="09:10", fci=None, ea=None, basal=False):
    formularios = [
        {
            "nombre": "Datos Antropométricos",
            "campos": [{"id": f"p-{visita_id}", "etiqueta": "Peso", "unidad": "kg", "valor": peso}],
        },
        {
            "nombre": "Signos vitales",
            "tomas": [{
                "numero": 1,
                "hora": hora_pa,
                "sistolica": sistolica,
                "diastolica": "80",
                "fc": "72",
                "ids": [f"h-{visita_id}", f"s-{visita_id}", f"d-{visita_id}", f"f-{visita_id}"],
            }],
        },
    ]
    if fci:
        formularios.append({
            "nombre": "Proceso de toma del consentimiento informado",
            "campos": [{"id": f"fci-{visita_id}", "etiqueta": "Horario de inicio de lectura del consentimiento", "valor": fci}],
        })
    if ea:
        formularios.append({
            "nombre": "Eventos Adversos",
            "campos": [{"id": f"ea-{visita_id}", "etiqueta": "El paciente tuvo algún evento adverso", "valor": ea}],
        })
    return {
        "protocolo": "QA-AUDIT",
        "participante": "DEMO-STATS-001",
        "visita": visita,
        "visita_id": visita_id,
        "fecha": fecha,
        "basal": basal,
        "fuente": "demo",
        "captura": {"formularios": formularios},
    }


def test_series_resumen_y_visitas():
    session, centro = _centro()
    importar_capturas(session, centro, [
        _paquete("V1", "1", "2026-10-07", "80", "120", fci="08:00", basal=True),
        _paquete("V2", "2", "2026-11-07", "81", "118", ea="Sí"),
    ])
    datos = series(session, centro, "DEMO-STATS-001", "QA-AUDIT")
    assert datos["resumen"]["visitas"] == 2
    assert datos["resumen"]["visitas_con_ea"] == 1
    assert datos["resumen"]["fci_registrados"] == 1
    assert datos["resumen"]["tomas_pa"] >= 2
    assert "peso" in datos["visitas"][0]["series"]
    assert datos["visitas"][0]["series"]["peso"][0]["valor"] == "80"


def test_hallazgos_horario_y_peso_sin_ea():
    session, centro = _centro()
    importar_capturas(session, centro, [
        _paquete("V1", "1", "2026-10-07", "80", "120", hora_pa="08:00", fci="09:00", basal=True),
        _paquete("V2", "2", "2026-11-07", "90", "118", hora_pa="10:00", fci="09:30", ea="Sí"),
    ])
    out = hallazgos(session, centro, protocolo="QA-AUDIT", participante="DEMO-STATS-001")
    reglas = {h["regla"] for h in out["hallazgos"]}
    assert "clin.horario_inconsistente" in reglas
    assert "clin.peso_delta" in reglas
    assert "ea_sin_cierre" not in reglas
    peso = next(h for h in out["hallazgos"] if h["regla"] == "clin.peso_delta")
    assert peso["evidencia"]["valores"]["actual"] == 90.0
    assert peso["evidencia"]["valores"]["delta_abs"] == 10.0


def test_sin_hallazgo_si_pa_despues_de_fci_y_peso_estable():
    session, centro = _centro()
    importar_capturas(session, centro, [
        _paquete("V1", "1", "2026-10-07", "80", "120", hora_pa="09:10", fci="08:00", basal=True),
        _paquete("V2", "2", "2026-11-07", "80.5", "118", hora_pa="09:20", fci="08:30", ea="No"),
    ])
    out = hallazgos(session, centro, protocolo="QA-AUDIT", participante="DEMO-STATS-001")
    assert out["hallazgos"] == []
