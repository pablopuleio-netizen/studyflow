"""Etapa 1: calidad del histórico (versionado, EA, cobertura, aislamiento)."""

from datetime import datetime, timezone

from app.clinical.historico import cobertura, importar_capturas
from app.clinical.models import Centro, MedicionHistorica, MedicionHistoricaRevision
from tests.test_formularios import _session
from tests.test_historico import _paquete


def _centro(codigo="C-CAL"):
    session = _session()
    session.add(Centro(codigo=codigo, nombre="Centro", creado_en=datetime.now(timezone.utc)))
    session.commit()
    return session, session.query(Centro).filter_by(codigo=codigo).one().id


def test_versionado_atomico_sin_revision_si_identico():
    session, centro = _centro("C-VER")
    primero = importar_capturas(session, centro, [_paquete("V1", "1", "2026-10-07", "80", "120", basal=True)])
    assert primero["creados"] == 4
    assert primero["revisiones"] == 0
    mismo = importar_capturas(session, centro, [_paquete("V1", "1", "2026-10-07", "80", "120", basal=True)])
    assert mismo["revisiones"] == 0
    assert mismo["sin_cambio"] == 4
    assert session.query(MedicionHistoricaRevision).count() == 0

    cambio = importar_capturas(session, centro, [_paquete("V1", "1", "2026-10-07", "81", "120", basal=True)])
    assert cambio["revisiones"] == 1
    assert cambio["actualizados"] == 1
    assert session.query(MedicionHistoricaRevision).count() == 1
    vigente = session.query(MedicionHistorica).filter_by(variable="peso").one()
    assert vigente.valor == "81"
    assert vigente.valor_original is not None
    assert vigente.unidad_canonica == "kg"
    assert vigente.rol_visita == "basal"
    assert vigente.fecha_clinica is not None
    rev = session.query(MedicionHistoricaRevision).one()
    assert rev.valor == "80"
    assert rev.medicion_id == vigente.id
    assert rev.centro_id == centro


def test_ea_si_no_nd_distintos_y_ausencia_no_inventa():
    session, centro = _centro("C-EA")
    no = _paquete("V1", "1", "2026-10-07", "80", "120")
    no["captura"]["formularios"].append(
        {"nombre": "Eventos Adversos", "campos": [{"id": "ea1", "etiqueta": "El paciente tuvo algún evento adverso", "valor": "No"}]}
    )
    importar_capturas(session, centro, [no])
    fila_no = session.query(MedicionHistorica).filter_by(variable="eventos_adversos", visita_origen="1").one()
    assert fila_no.valor == "No" and fila_no.disponibilidad == "no"

    nd = _paquete("V2", "2", "2026-11-07", "80", "120")
    nd["captura"]["formularios"].append(
        {"nombre": "Eventos Adversos", "campos": [{"id": "ea2", "etiqueta": "El paciente tuvo algún evento adverso", "valor": ""}]}
    )
    importar_capturas(session, centro, [nd])
    fila_nd = session.query(MedicionHistorica).filter_by(variable="eventos_adversos", visita_origen="2").one()
    assert fila_nd.valor == "ND" and fila_nd.disponibilidad == "nd"

    sin = _paquete("V3", "3", "2026-12-07", "80", "120")
    importar_capturas(session, centro, [sin])
    assert session.query(MedicionHistorica).filter_by(variable="eventos_adversos", visita_origen="3").count() == 0


def test_cobertura_y_aislamiento_entre_centros():
    session, centro_a = _centro("C-A")
    session.add(Centro(codigo="C-B", nombre="Otro", creado_en=datetime.now(timezone.utc)))
    session.commit()
    centro_b = session.query(Centro).filter_by(codigo="C-B").one().id

    importar_capturas(session, centro_a, [_paquete("V1", "1", "2026-10-07", "80", "120", basal=True)])
    importar_capturas(session, centro_b, [
        {
            **_paquete("V1", "1", "2026-10-07", "70", "110", basal=True),
            "participante": "OTRO-001",
            "protocolo": "GZVA",
        }
    ])

    cob_a = cobertura(session, centro_a, protocolo="GZVA", incluir_no_clinicos=True)
    cob_b = cobertura(session, centro_b, protocolo="GZVA", incluir_no_clinicos=True)
    assert cob_a["resumen"]["pacientes"] == 1
    assert cob_a["pacientes"][0]["participante"] == "FICTICIO-001"
    assert cob_b["pacientes"][0]["participante"] == "OTRO-001"
    assert session.query(MedicionHistorica).filter_by(centro_id=centro_a).count() == 4
    assert session.query(MedicionHistorica).filter_by(centro_id=centro_b).count() == 4
    assert all(f.centro_id == centro_a for f in session.query(MedicionHistorica).filter_by(centro_id=centro_a))


def test_posicion_solo_si_viene_en_origen():
    session, centro = _centro("C-POS")
    paquete = _paquete("V1", "1", "2026-10-07", "80", "120")
    paquete["captura"]["formularios"][1]["tomas"][0]["posicion"] = "sentado"
    importar_capturas(session, centro, [paquete])
    pas = session.query(MedicionHistorica).filter_by(variable="pa_sistolica").one()
    assert pas.posicion == "sentado"
    sin = _paquete("V2", "2", "2026-11-07", "80", "118")
    importar_capturas(session, centro, [sin])
    pas2 = session.query(MedicionHistorica).filter_by(variable="pa_sistolica", visita_origen="2").one()
    assert pas2.posicion is None
