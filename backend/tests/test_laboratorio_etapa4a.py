"""Etapa 4A — resultados de laboratorio, 360°, reglas QA (solo sintético)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from app.clinical.auditoria_motor.reglas_lab import evaluar_laboratorio
from app.clinical.auditoria_motor.catalogo import asegurar_catalogo
from app.clinical.estadisticas import paciente_360
from app.clinical.laboratorio_catalogo import listar_analitos, normalizar_codigo
from app.clinical.laboratorio_resultados import incorporar, incorporar_lote, paciente_laboratorio, revisiones_de
from app.clinical.models import Centro, ResultadoLaboratorio
from tests.test_formularios import _session


def _centro(codigo="C-LAB4A"):
    session = _session()
    session.add(Centro(codigo=codigo, nombre="Lab QA", creado_en=datetime.now(timezone.utc)))
    session.commit()
    return session, session.query(Centro).filter_by(codigo=codigo).one().id


def _base(**kw):
    d = {
        "origen_id": "lab:1",
        "protocolo": "GZVA",
        "participante": "P-LAB-1",
        "visita": "V1",
        "visita_origen": "v1",
        "parametro_original": "Creatinina",
        "parametro_codigo": "creatinina",
        "valor": "0.9",
        "valor_numerico": 0.9,
        "unidad_original": "mg/dL",
        "unidad_normalizada": "mg/dL",
        "ref_min": 0.6,
        "ref_max": 1.2,
        "laboratorio_origen": "central",
        "tipo_muestra": "sangre",
        "extraccion_en": "2026-01-10T08:30:00+00:00",
        "resultado_en": "2026-01-10",
        "es_basal": True,
        "fuente": "test",
    }
    d.update(kw)
    return d


def test_catalogo_extensible_sin_codigo_central():
    codes = {a["codigo"] for a in listar_analitos()}
    assert "creatinina" in codes and "tfge" in codes and "bilirrubina" in codes
    assert normalizar_codigo("Creatinine") == "creatinina"
    assert normalizar_codigo("egfr") == "tfge"
    assert normalizar_codigo("analito_inventado_xyz") is None


def test_incorporar_revision_append_only_y_no_infiere_cs():
    session, centro = _centro("C-LAB4A-1")
    f1 = incorporar(session, centro, _base())
    session.commit()
    assert f1.cs_ncs is None
    assert f1.es_basal is True

    incorporar(session, centro, _base(valor="1.0", valor_numerico=1.0, cs_ncs="NCS"))
    session.commit()
    revs = revisiones_de(session, centro, f1.id)
    assert revs is not None
    assert len(revs["revisiones"]) == 1
    assert revs["revisiones"][0]["snapshot"]["valor"] == "0.9"
    assert revs["resultado"]["cs_ncs"] == "NCS"
    assert revs["resultado"]["valor"] == "1.0"


def test_nd_no_es_normal_ni_entra_en_serie():
    session, centro = _centro("C-LAB4A-2")
    incorporar_lote(session, centro, [
        _base(origen_id="lab:basal", es_basal=True),
        _base(origen_id="lab:nd", valor="", disponibilidad="nd", visita="V2", visita_origen="v2", es_basal=False, resultado_en="2026-02-10"),
        _base(origen_id="lab:v3", valor="1.1", valor_numerico=1.1, visita="V3", visita_origen="v3", es_basal=False, resultado_en="2026-03-10", extraccion_en="2026-03-10T08:00:00+00:00"),
    ])
    lab = paciente_laboratorio(session, centro, "P-LAB-1", "GZVA", parametro="creatinina")
    serie = lab["series"]["creatinina"]
    assert serie["nd_omitidos"] == 1
    assert serie["total"] == 2
    assert all(p["valor"] for p in serie["puntos"])


def test_paciente_360_incluye_laboratorio():
    session, centro = _centro("C-LAB4A-3")
    incorporar_lote(session, centro, [
        _base(origen_id="lab:c1", es_basal=True),
        _base(
            origen_id="lab:k1",
            parametro_original="Potasio",
            parametro_codigo="potasio",
            valor="4.2",
            valor_numerico=4.2,
            unidad_original="mEq/L",
            ref_min=3.5,
            ref_max=5.1,
            es_basal=True,
        ),
        _base(
            origen_id="lab:c2",
            visita="V2",
            visita_origen="v2",
            valor="1.3",
            valor_numerico=1.3,
            es_basal=False,
            resultado_en="2026-02-10",
            extraccion_en="2026-02-10T08:00:00+00:00",
            anormal_informado=True,
        ),
    ])
    ficha = paciente_360(session, centro, "P-LAB-1", "GZVA")
    assert "laboratorio" in ficha
    lab = ficha["laboratorio"]
    ids = {t["id"] for t in lab["tarjetas"] if t.get("ultimo")}
    assert "creatinina" in ids and "potasio" in ids
    creat = next(t for t in lab["tarjetas"] if t["id"] == "creatinina")
    assert creat["delta_basal"]["absoluto"] == 0.4
    assert creat["ultimo"]["anormal_informado"] is True
    # Fuera de rango informativo ≠ regla de inconsistencia
    hist = next(r for r in lab["historico"] if r["origen_id"] == "lab:c2")
    assert hist["fuera_de_rango_referencia"] is True


def test_reglas_calidad_lab_distinguen_fuera_rango():
    session, centro = _centro("C-LAB4A-4")
    asegurar_catalogo(session)
    session.commit()
    id_dup = "identidad-dup-urea-001"
    items = [
        # Fuera de rango pero datos coherentes → NO debe generar lab.rango_incoherente
        _base(origen_id="ok:fuera", valor="1.5", valor_numerico=1.5, ref_min=0.6, ref_max=1.2, visita="V1", visita_origen="ok1"),
        # Unidad incompatible
        _base(origen_id="bad:u", valor="90", valor_numerico=90, unidad_original="umol/L", visita="V2", visita_origen="badu"),
        # Rango incoherente
        _base(origen_id="bad:r", valor="4.0", valor_numerico=4.0, parametro_codigo="potasio", parametro_original="K", unidad_original="mEq/L", ref_min=5.5, ref_max=3.5, visita="V3", visita_origen="badr"),
        # Fecha inconsistente
        _base(origen_id="bad:f", valor="140", valor_numerico=140, parametro_codigo="sodio", parametro_original="Na", unidad_original="mEq/L", extraccion_en="2026-01-12T09:00:00+00:00", resultado_en="2026-01-10", visita="V4", visita_origen="badf"),
        # Duplicados
        _base(origen_id="dup:a", identidad=id_dup, parametro_codigo="urea", parametro_original="Urea", valor="30", valor_numerico=30, unidad_original="mg/dL", visita="V5", visita_origen="dup"),
        _base(origen_id="dup:b", identidad=id_dup, parametro_codigo="urea", parametro_original="Urea", valor="30", valor_numerico=30, unidad_original="mg/dL", visita="V5", visita_origen="dup"),
        # Contradictorios
        _base(origen_id="ctr:a", parametro_codigo="hemoglobina", parametro_original="Hb", valor="13.5", valor_numerico=13.5, unidad_original="g/dL", visita="V6", visita_origen="ctr", extraccion_en="2026-01-15T10:00:00+00:00", laboratorio_origen="central"),
        _base(origen_id="ctr:b", parametro_codigo="hemoglobina", parametro_original="Hb", valor="12.0", valor_numerico=12.0, unidad_original="g/dL", visita="V6", visita_origen="ctr", extraccion_en="2026-01-15T10:00:00+00:00", laboratorio_origen="central"),
        # Cambio llamativo creatinina
        _base(origen_id="ch:1", valor="0.9", valor_numerico=0.9, visita="V7", visita_origen="ch1", resultado_en="2026-01-01", extraccion_en="2026-01-01T08:00:00+00:00", es_basal=True),
        _base(origen_id="ch:2", valor="1.4", valor_numerico=1.4, visita="V8", visita_origen="ch2", resultado_en="2026-02-01", extraccion_en="2026-02-01T08:00:00+00:00", es_basal=False),
    ]
    incorporar_lote(session, centro, items)
    hall = evaluar_laboratorio(session, centro, fuentes=frozenset({"test"}))
    codigos = {h["regla_codigo"] for h in hall}
    assert "lab.unidad_incompatible" in codigos
    assert "lab.rango_incoherente" in codigos
    assert "lab.fecha_inconsistente" in codigos
    assert "lab.duplicado" in codigos
    assert "lab.resultado_contradictorio" in codigos
    assert "lab.cambio_llamativo" in codigos
    # El fuera de rango coherente no genera lab.rango_incoherente por sí solo
    rangos = [h for h in hall if h["regla_codigo"] == "lab.rango_incoherente"]
    assert all(h["valores"]["ref_min"] > h["valores"]["ref_max"] for h in rangos)


def test_analito_fuera_de_catalogo_se_conserva():
    session, centro = _centro("C-LAB4A-5")
    incorporar(session, centro, _base(
        origen_id="lab:extra",
        parametro_original="Lipasa",
        parametro_codigo="",
        valor="40",
        valor_numerico=40,
        unidad_original="U/L",
    ))
    session.commit()
    fila = session.query(ResultadoLaboratorio).filter_by(origen_id="lab:extra").one()
    assert fila.parametro_codigo  # slug estable
    lab = paciente_laboratorio(session, centro, "P-LAB-1", "GZVA")
    assert any(t["id"] == fila.parametro_codigo for t in lab["tarjetas"])
