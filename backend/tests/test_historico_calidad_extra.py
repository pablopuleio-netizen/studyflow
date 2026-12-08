"""Cobertura adicional Etapa 1 antes de Paciente 360°."""

from datetime import datetime, timezone

from app.clinical.historico import importar_capturas, listar_revisiones
from app.clinical.models import Centro, MedicionHistorica, MedicionHistoricaRevision
from tests.test_formularios import _session
from tests.test_historico import _paquete


def _centro(codigo="C-X"):
    session = _session()
    session.add(Centro(codigo=codigo, nombre="Centro", creado_en=datetime.now(timezone.utc)))
    session.commit()
    return session, session.query(Centro).filter_by(codigo=codigo).one().id


def test_aislamiento_revisiones_entre_centros():
    session, centro_a = _centro("C-RA")
    session.add(Centro(codigo="C-RB", nombre="B", creado_en=datetime.now(timezone.utc)))
    session.commit()
    centro_b = session.query(Centro).filter_by(codigo="C-RB").one().id

    importar_capturas(session, centro_a, [_paquete("V1", "1", "2026-10-07", "80", "120", basal=True)])
    importar_capturas(session, centro_a, [_paquete("V1", "1", "2026-10-07", "81", "120", basal=True)])
    importar_capturas(session, centro_b, [
        {**_paquete("V1", "1", "2026-10-07", "70", "110", basal=True), "participante": "OTRO"},
    ])
    importar_capturas(session, centro_b, [
        {**_paquete("V1", "1", "2026-10-07", "71", "110", basal=True), "participante": "OTRO"},
    ])

    revs_a = session.query(MedicionHistoricaRevision).filter_by(centro_id=centro_a).all()
    revs_b = session.query(MedicionHistoricaRevision).filter_by(centro_id=centro_b).all()
    assert revs_a and all(r.centro_id == centro_a for r in revs_a)
    assert revs_b and all(r.centro_id == centro_b for r in revs_b)
    peso_a = session.query(MedicionHistorica).filter_by(centro_id=centro_a, variable="peso").one()
    lecturas = listar_revisiones(session, centro_a, peso_a.id)
    assert lecturas["valor_vigente"] == "81"
    assert lecturas["revisiones"][0]["valor"] == "80"
    # Otro centro no ve la medición
    assert listar_revisiones(session, centro_b, peso_a.id)["revisiones"] == []


def test_captura_parcial_vacia_no_borra_valor_valido():
    session, centro = _centro("C-PAR")
    importar_capturas(session, centro, [_paquete("V1", "1", "2026-10-07", "80", "120", basal=True)])
    assert session.query(MedicionHistorica).filter_by(variable="peso").one().valor == "80"

    vacia = {
        "protocolo": "GZVA",
        "participante": "FICTICIO-001",
        "visita": "V1",
        "visita_id": "1",
        "fecha": "2026-10-07",
        "basal": True,
        "observado_en": datetime.now(timezone.utc).isoformat(),
        "captura": {"formularios": [{"nombre": "Datos Antropométricos", "campos": []}]},
    }
    out = importar_capturas(session, centro, [vacia])
    assert out["creados"] == 0
    assert out["actualizados"] == 0
    assert session.query(MedicionHistorica).filter_by(variable="peso").one().valor == "80"
    assert session.query(MedicionHistoricaRevision).count() == 0


def test_captura_antigua_no_reemplaza_reciente():
    session, centro = _centro("C-OLD")
    reciente = _paquete("V1", "1", "2026-10-07", "80", "120", basal=True)
    reciente["observado_en"] = "2026-10-08T12:00:00+00:00"
    importar_capturas(session, centro, [reciente])
    antigua = _paquete("V1", "1", "2026-10-07", "99", "140", basal=True)
    antigua["observado_en"] = "2026-10-07T08:00:00+00:00"
    out = importar_capturas(session, centro, [antigua])
    assert out["omitidos"] == 4
    assert session.query(MedicionHistorica).filter_by(variable="peso").one().valor == "80"
    assert session.query(MedicionHistoricaRevision).count() == 0


def test_atomicidad_revision_y_vigente_en_misma_transaccion():
    session, centro = _centro("C-ATM")
    importar_capturas(session, centro, [_paquete("V1", "1", "2026-10-07", "80", "120", basal=True)])
    importar_capturas(session, centro, [_paquete("V1", "1", "2026-10-07", "81", "120", basal=True)])
    session.commit()
    peso = session.query(MedicionHistorica).filter_by(variable="peso").one()
    assert peso.valor == "81"
    assert session.query(MedicionHistoricaRevision).filter_by(medicion_id=peso.id).count() == 1
    # Fallo simulado: rollback revierte revisión nueva y cambio de vigente juntos.
    peso.valor = "82"
    session.add(MedicionHistoricaRevision(
        centro_id=centro,
        medicion_id=peso.id,
        origen_id=peso.origen_id,
        protocolo=peso.protocolo,
        participante=peso.participante,
        visita=peso.visita,
        visita_origen=peso.visita_origen,
        variable=peso.variable,
        toma=peso.toma,
        valor="81",
        disponibilidad="si",
        referencia_alpha=peso.referencia_alpha,
        importado_en=peso.importado_en,
        reemplazado_en=datetime.now(timezone.utc),
    ))
    session.flush()
    session.rollback()
    session.expire_all()
    assert session.query(MedicionHistorica).filter_by(variable="peso").one().valor == "81"
    assert session.query(MedicionHistoricaRevision).filter_by(medicion_id=peso.id).count() == 1


def test_revisiones_solo_lectura_api_sin_mutadores():
    from pathlib import Path
    import re
    fuente = Path(__file__).resolve().parents[1] / "app" / "clinical" / "historico_api.py"
    texto = fuente.read_text(encoding="utf-8")
    assert "revisiones" in texto
    assert re.search(r'@router\.get\("/mediciones/\{medicion_id\}/revisiones"\)', texto)
    assert not re.search(r'@router\.(put|patch|delete)\(.*revision', texto, re.I)


def test_compatibilidad_filas_migradas_sin_campos_nuevos():
    from datetime import date
    session, centro = _centro("C-MIG")
    ahora = datetime.now(timezone.utc)
    # Simula fila previa a Etapa 1: sin fecha_clinica / valor_original / unidad_canonica.
    session.add(MedicionHistorica(
        centro_id=centro,
        protocolo="GZVA",
        participante="MIG-001",
        visita="V1",
        visita_origen="9",
        fecha=date(2026, 1, 1),
        fecha_clinica=None,
        es_basal=True,
        rol_visita="desconocido",
        variable="peso",
        toma=None,
        valor="75",
        valor_original=None,
        unidad="kg",
        unidad_original=None,
        unidad_canonica=None,
        disponibilidad="si",
        referencia_alpha="legacy",
        origen_id="GZVA|MIG-001|9|peso|0",
        importado_en=ahora,
    ))
    session.commit()
    fila = session.query(MedicionHistorica).filter_by(participante="MIG-001").one()
    assert fila.valor == "75"
    assert fila.fecha_clinica is None
    paquete = _paquete("V1", "9", "2026-01-01", "75", "120", basal=True)
    paquete["participante"] = "MIG-001"
    out = importar_capturas(session, centro, [paquete])
    assert out["revisiones"] == 0
    fila = session.query(MedicionHistorica).filter_by(participante="MIG-001", variable="peso").one()
    assert fila.valor == "75"
    assert fila.fecha_clinica is not None
