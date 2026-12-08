"""Etapa 3: motor de auditoría clínica QA — reglas, idempotencia, permisos, reevaluación."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from app.clinical.auditoria_motor import evaluar_y_materializar, listar_hallazgos, revisar_hallazgo
from app.clinical.auditoria_motor.catalogo import asegurar_catalogo
from app.clinical.auditoria_motor.reglas import evaluar_todas
from app.clinical.auditoria_motor.servicio import FUENTES_QA
from app.clinical.models import Centro, HallazgoClinico, MedicionHistorica, MedicionHistoricaRevision
from tests.test_formularios import _session


def _ahora():
    return datetime.now(timezone.utc)


def _centro(codigo="C-AUD"):
    session = _session()
    session.add(Centro(codigo=codigo, nombre="QA", creado_en=_ahora()))
    session.commit()
    return session, session.query(Centro).filter_by(codigo=codigo).one().id


def _med(
    session,
    centro,
    *,
    participante="DEMO-AUD-001",
    protocolo="QA-AUDIT",
    visita="V1",
    visita_origen="q1",
    variable="peso",
    valor="80",
    fuente="demo",
    fecha=None,
    basal=False,
    toma=None,
    hora=None,
    posicion=None,
    unidad="kg",
    unidad_canonica=None,
    seccion=None,
    origen=None,
):
    fecha = fecha or date(2026, 1, 1)
    oid = origen or f"{protocolo}|{participante}|{visita_origen}|{variable}|{toma or 0}|{fuente}|{valor}"
    fila = MedicionHistorica(
        centro_id=centro,
        origen_id=oid[:200],
        protocolo=protocolo,
        participante=participante,
        visita=visita,
        visita_origen=visita_origen,
        fecha=fecha,
        fecha_clinica=fecha,
        es_basal=basal,
        rol_visita="basal" if basal else "seguimiento",
        variable=variable,
        toma=toma,
        valor=str(valor),
        unidad=unidad,
        unidad_canonica=unidad_canonica or unidad,
        hora=hora,
        posicion=posicion,
        disponibilidad="si",
        referencia_alpha=f"ref-{variable}",
        fuente=fuente,
        seccion=seccion,
        importado_en=_ahora(),
    )
    session.add(fila)
    session.flush()
    return fila


def test_catalogo_doce_reglas():
    session, _centro_id = _centro("C-CAT")
    cat = asegurar_catalogo(session)
    codigos = {r["codigo"] for r in cat}
    assert len(codigos) >= 12
    assert "clin.peso_delta" in codigos
    assert "clin.dato_faltante_esperado" in codigos


def test_contrato_listar_incluye_umbrales_compatibles():
    """Frontend legado lee umbrales.peso_delta_kg; no debe ser undefined."""
    session, centro = _centro("C-CONTRATO")
    out = listar_hallazgos(session, centro)
    assert "umbrales" in out and out["umbrales"] is not None
    assert "peso_delta_kg" in out["umbrales"]
    assert "peso_delta_pct" in out["umbrales"]
    assert out["umbrales"]["peso_delta_kg"] == 5.0
    assert out["umbrales"]["peso_delta_pct"] == 5.0
    assert out.get("total") == 0
    assert out.get("hallazgos") == []
    assert isinstance(out.get("no_evaluables"), list)
    assert out["indicadores"]["total"] == 0


def test_peso_positivo_y_negativo():
    session, centro = _centro("C-PESO")
    _med(session, centro, visita="V1", visita_origen="p1", valor="80", basal=True, fecha=date(2026, 1, 1))
    _med(session, centro, visita="V2", visita_origen="p2", valor="86", fecha=date(2026, 2, 1), origen="peso-v2")
    pos = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    assert any(c["regla_codigo"] == "clin.peso_delta" for c in pos)

    session2, centro2 = _centro("C-PESO2")
    _med(session2, centro2, visita="V1", visita_origen="p1", valor="80", basal=True)
    _med(session2, centro2, visita="V2", visita_origen="p2", valor="81", fecha=date(2026, 2, 1), origen="peso-ok")
    neg = evaluar_todas(session2, centro2, fuentes=FUENTES_QA)
    assert not any(c["regla_codigo"] == "clin.peso_delta" for c in neg)


def test_pa_incompatible_y_fc():
    session, centro = _centro("C-PA")
    _med(session, centro, variable="pa_sistolica", valor="110", unidad="mmHg", toma=1, visita_origen="vpa")
    _med(session, centro, variable="pa_diastolica", valor="120", unidad="mmHg", toma=1, visita_origen="vpa", origen="pad")
    _med(session, centro, variable="fc", valor="150", unidad="lpm", toma=1, visita_origen="vpa", origen="fc")
    out = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    reglas = {c["regla_codigo"] for c in out}
    assert "clin.pa_incompatible" in reglas
    assert "clin.fc_inusual" in reglas


def test_no_compara_posiciones_distintas_en_serie_pa():
    session, centro = _centro("C-POS")
    _med(session, centro, variable="pa_sistolica", valor="120", unidad="mmHg", toma=1, posicion="sentado", visita="V1", visita_origen="a", fecha=date(2026, 1, 1))
    _med(session, centro, variable="pa_sistolica", valor="160", unidad="mmHg", toma=1, posicion="de_pie", visita="V2", visita_origen="b", fecha=date(2026, 2, 1), origen="pas2")
    out = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    assert not any(c["regla_codigo"] == "clin.pa_variacion" for c in out)


def test_faltante_solo_con_expectativa_explicita():
    session, centro = _centro("C-FALT")
    _med(session, centro, variable="peso", valor="80", visita_origen="f1")
    # Sin expectativa → no alerta de talla
    out = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    assert not any(c["regla_codigo"] == "clin.dato_faltante_esperado" for c in out)
    _med(session, centro, variable="expectativa", valor="talla", visita_origen="f1", origen="exp-talla", unidad=None, unidad_canonica=None)
    out2 = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    assert any(c["regla_codigo"] == "clin.dato_faltante_esperado" for c in out2)


def test_discrepancia_fuentes_requiere_fixture():
    session, centro = _centro("C-DISC")
    _med(session, centro, variable="peso", valor="80", fuente="demo", seccion="fuente_comparable", visita_origen="same")
    _med(session, centro, variable="peso", valor="90", fuente="test", seccion="fuente_comparable", visita_origen="same", origen="peso-test")
    out = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    assert any(c["regla_codigo"] == "clin.discrepancia_fuentes" for c in out)

    session2, centro2 = _centro("C-DISC2")
    _med(session2, centro2, variable="peso", valor="80", fuente="demo", visita_origen="x")
    _med(session2, centro2, variable="peso", valor="90", fuente="test", visita_origen="x", origen="y")
    out2 = evaluar_todas(session2, centro2, fuentes=FUENTES_QA)
    assert not any(c["regla_codigo"] == "clin.discrepancia_fuentes" for c in out2)


def test_idempotencia_evaluacion():
    session, centro = _centro("C-IDEM")
    _med(session, centro, visita="V1", visita_origen="i1", valor="70", basal=True)
    _med(session, centro, visita="V2", visita_origen="i2", valor="80", fecha=date(2026, 2, 1), origen="i2")
    a = evaluar_y_materializar(session, centro)
    b = evaluar_y_materializar(session, centro)
    assert a["creados"] >= 1
    assert b["creados"] == 0
    vigente = session.query(HallazgoClinico).filter_by(centro_id=centro, vigencia="vigente").count()
    assert vigente >= 1
    ids = [h.identidad for h in session.query(HallazgoClinico).filter_by(centro_id=centro).all()]
    assert len(ids) == len(set(ids))


def test_reevaluacion_conserva_revision():
    session, centro = _centro("C-REV")
    m1 = _med(session, centro, visita="V1", visita_origen="r1", valor="70", basal=True)
    m2 = _med(session, centro, visita="V2", visita_origen="r2", valor="80", fecha=date(2026, 2, 1), origen="r2")
    evaluar_y_materializar(session, centro)
    h = session.query(HallazgoClinico).filter_by(centro_id=centro, regla_codigo="clin.peso_delta").one()
    revisar_hallazgo(session, centro, h.id, estado_revision="justificado", observaciones="OK clínico", actor_id=1)
    # cambiar evidencia
    m2.valor = "92"
    session.flush()
    evaluar_y_materializar(session, centro)
    h2 = session.get(HallazgoClinico, h.id)
    assert h2.estado_revision == "justificado"
    assert h2.observaciones == "OK clínico"
    assert h2.huella_evidencia != h.huella_evidencia or h2.valores.get("actual") == 92.0


def test_alpha_no_entra_en_evaluacion():
    session, centro = _centro("C-ALPHA")
    _med(session, centro, visita="V1", visita_origen="a1", valor="70", basal=True, fuente="alpha", participante="J2A-MC-GZVA-82687-99999")
    _med(session, centro, visita="V2", visita_origen="a2", valor="90", fuente="alpha", participante="J2A-MC-GZVA-82687-99999", fecha=date(2026, 2, 1), origen="a2")
    out = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    assert out == []
    mat = evaluar_y_materializar(session, centro)
    assert mat["candidatos"] == 0


def test_aislamiento_entre_centros():
    session, c1 = _centro("C-ISO-A")
    _med(session, c1, valor="70", basal=True, visita_origen="x1")
    _med(session, c1, valor="90", visita_origen="x2", fecha=date(2026, 2, 1), origen="x2")
    evaluar_y_materializar(session, c1)
    session2, c2 = _centro("C-ISO-B")
    lista = listar_hallazgos(session2, c2)
    assert lista["indicadores"]["total"] == 0
    assert session.query(HallazgoClinico).filter_by(centro_id=c1).count() >= 1


def test_cambio_historico_no_por_mera_edicion_leve():
    session, centro = _centro("C-HIST")
    m = _med(session, centro, valor="80", visita_origen="h1")
    session.add(
        MedicionHistoricaRevision(
            centro_id=centro,
            medicion_id=m.id,
            origen_id=m.origen_id,
            protocolo=m.protocolo,
            participante=m.participante,
            visita=m.visita,
            visita_origen=m.visita_origen,
            variable=m.variable,
            toma=m.toma,
            valor="79.5",
            unidad=m.unidad,
            unidad_canonica=m.unidad_canonica,
            disponibilidad="si",
            referencia_alpha=m.referencia_alpha,
            importado_en=_ahora(),
            reemplazado_en=_ahora(),
        )
    )
    session.flush()
    out = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    assert not any(c["regla_codigo"] == "clin.cambio_historico" for c in out)


def test_repeticion_multiparametro():
    session, centro = _centro("C-REP")
    for var, val, u in (("peso", "80", "kg"), ("talla", "170", "cm"), ("cintura", "90", "cm"), ("fc", "70", "lpm")):
        _med(session, centro, variable=var, valor=val, unidad=u, visita="V1", visita_origen="rep1", fecha=date(2026, 1, 1), origen=f"1-{var}")
        _med(session, centro, variable=var, valor=val, unidad=u, visita="V2", visita_origen="rep2", fecha=date(2026, 2, 1), origen=f"2-{var}")
    out = evaluar_todas(session, centro, fuentes=FUENTES_QA)
    assert any(c["regla_codigo"] == "clin.repeticion_multiparametro" for c in out)
