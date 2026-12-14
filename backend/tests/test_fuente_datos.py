"""Procedencia alpha/demo/test/desconocido y exclusión de estadísticas clínicas."""

from datetime import datetime, timezone

from app.clinical.estadisticas import listado_pacientes
from app.clinical.fuente_datos import clasificar_fuente
from app.clinical.historico import cobertura, importar_capturas
from app.clinical.models import Centro, MedicionHistorica
from tests.test_formularios import _session
from tests.test_historico import _paquete


def test_clasificar_no_solo_prefijo():
    assert clasificar_fuente(fuente_explicita="demo", participante="J2A-MC-GZVA-82687-10293") == "demo"
    assert clasificar_fuente(participante="DEMO-360", visita_origen="999") == "demo"
    assert clasificar_fuente(participante="X", visita_origen="3601") == "demo"
    assert clasificar_fuente(participante="FICTICIO-HIST") == "test"
    assert clasificar_fuente(participante="J2A-MC-GZVA-82687-10293", origen_captura="alpha") == "alpha"
    assert clasificar_fuente(participante="SIN-MARCA", origen_captura=None) == "desconocido"
    # Canal alpha débil: DEMO gana.
    assert clasificar_fuente(participante="DEMO-UNO", origen_captura="alpha") == "demo"


def test_estadisticas_excluyen_demo_por_defecto():
    session = _session()
    session.add(Centro(codigo="C-FUE", nombre="Centro", creado_en=datetime.now(timezone.utc)))
    session.commit()
    centro = session.query(Centro).one().id

    real = _paquete("V1", "1", "2026-10-07", "80", "120", basal=True)
    real["participante"] = "J2A-MC-GZVA-82687-99999"
    real["fuente"] = "alpha"
    demo = _paquete("V1", "3601", "2026-10-07", "70", "110", basal=True)
    demo["participante"] = "DEMO-360"
    demo["fuente"] = "demo"
    importar_capturas(session, centro, [real, demo])
    session.commit()

    fuentes = {f.participante: f.fuente for f in session.query(MedicionHistorica).filter_by(centro_id=centro)}
    assert fuentes["J2A-MC-GZVA-82687-99999"] == "alpha"
    assert fuentes["DEMO-360"] == "demo"

    assert listado_pacientes(session, centro)["total"] == 0
    lista = listado_pacientes(session, centro, q="82687")
    assert lista["total"] == 1
    assert lista["pacientes"][0]["participante"] == "J2A-MC-GZVA-82687-99999"
    assert "demo" not in lista["fuentes"]

    lista_all = listado_pacientes(session, centro, q="360", incluir_no_clinicos=True)
    assert lista_all["total"] >= 1
    lista_demo = listado_pacientes(session, centro, q="DEMO-360", incluir_no_clinicos=True)
    assert any(p["participante"] == "DEMO-360" for p in lista_demo["pacientes"])

    cob = cobertura(session, centro)
    assert cob["resumen"]["pacientes"] == 1
    cob_all = cobertura(session, centro, incluir_no_clinicos=True)
    assert cob_all["resumen"]["pacientes"] == 2
