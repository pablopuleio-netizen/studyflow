"""Identidad canónica de protocolos: aliases por centro, dedupe lectura, sin fusión física."""

from datetime import datetime, timezone

from app.clinical.estadisticas import listado_pacientes, paciente_360
from app.clinical.historico import cobertura, consultar, importar_capturas
from app.clinical.models import Centro, MedicionHistorica, Protocolo, ReferenciaExterna
from app.clinical.protocolo_identidad import (
    dedupe_mediciones_lectura,
    resolver_protocolo,
)
from tests.test_formularios import _session
from tests.test_historico import _paquete


def _ahora():
    return datetime.now(timezone.utc)


def _centro_con_j2a(codigo="C-ID"):
    session = _session()
    session.add(Centro(codigo=codigo, nombre="Centro", creado_en=_ahora()))
    session.commit()
    centro = session.query(Centro).filter_by(codigo=codigo).one()
    proto = Protocolo(
        centro_id=centro.id,
        codigo="J2A-MC-GZVA",
        titulo="GZVA",
        referencia_origen="28",
        estado="activo",
        creado_en=_ahora(),
    )
    session.add(proto)
    session.flush()
    for alias in ("02", "GZVA"):
        session.add(
            ReferenciaExterna(
                centro_id=centro.id,
                protocolo_id=proto.id,
                sistema="alpha",
                tipo="alias_codigo",
                id_externo=alias,
                alcance="historico",
                entidad="protocolo",
                entidad_id=proto.id,
                creado_en=_ahora(),
            )
        )
    session.commit()
    return session, centro.id, proto.id


def test_resolver_02_gzva_j2a_mismo_centro():
    session, centro, proto_id = _centro_con_j2a()
    for etiqueta in ("02", "GZVA", "J2A-MC-GZVA", "28"):
        res = resolver_protocolo(session, centro, etiqueta)
        assert res.codigo_canonico == "J2A-MC-GZVA"
        assert res.protocolo_id == proto_id
        assert "02" in res.aliases
        assert "GZVA" in res.aliases


def test_02_no_es_alias_global_en_otro_centro():
    session, centro_a, _ = _centro_con_j2a("C-A-ID")
    session.add(Centro(codigo="C-B-ID", nombre="Otro", creado_en=_ahora()))
    session.commit()
    centro_b = session.query(Centro).filter_by(codigo="C-B-ID").one().id
    session.add(
        Protocolo(
            centro_id=centro_b,
            codigo="OTRO-02",
            titulo="Otro",
            referencia_origen="99",
            estado="activo",
            creado_en=_ahora(),
        )
    )
    session.commit()
    # En centro B, "02" no hereda J2A del centro A.
    res_b = resolver_protocolo(session, centro_b, "02")
    assert res_b.codigo_canonico == "02"
    assert res_b.protocolo_id is None
    res_a = resolver_protocolo(session, centro_a, "02")
    assert res_a.codigo_canonico == "J2A-MC-GZVA"


def test_import_canonico_conserva_etiqueta_y_no_duplica_por_alias():
    session, centro, proto_id = _centro_con_j2a("C-IMP")
    p02 = _paquete("V1", "1", "2026-10-07", "80", "120", basal=True)
    p02["protocolo"] = "02"
    r1 = importar_capturas(session, centro, [p02])
    assert r1["creados"] == 4
    filas = session.query(MedicionHistorica).filter_by(centro_id=centro).all()
    assert all(f.protocolo == "J2A-MC-GZVA" for f in filas)
    assert all(f.protocolo_etiqueta_alpha == "02" for f in filas)
    assert all(f.protocolo_id == proto_id for f in filas)

    p_gzva = _paquete("V1", "1", "2026-10-07", "80", "120", basal=True)
    p_gzva["protocolo"] = "GZVA"
    r2 = importar_capturas(session, centro, [p_gzva])
    assert r2["creados"] == 0
    assert r2["sin_cambio"] == 4
    assert session.query(MedicionHistorica).filter_by(centro_id=centro).count() == 4


def test_lectura_unifica_pares_iguales_y_reporta_conflictos():
    session, centro, _ = _centro_con_j2a("C-DED")
    ahora = _ahora()
    # Par equivalente con mismo valor.
    session.add_all([
        MedicionHistorica(
            centro_id=centro, origen_id="02|P1|10|peso|0", protocolo="02",
            participante="P1", visita="V1", visita_origen="10", variable="peso",
            valor="80", unidad="kg", referencia_alpha="sf_peso", fuente="alpha", importado_en=ahora,
        ),
        MedicionHistorica(
            centro_id=centro, origen_id="J2A-MC-GZVA|P1|10|peso|0", protocolo="J2A-MC-GZVA",
            participante="P1", visita="V1", visita_origen="10", variable="peso",
            valor="80", unidad="kg", referencia_alpha="sf_peso", fuente="alpha", importado_en=ahora,
        ),
        # Conflicto de valor.
        MedicionHistorica(
            centro_id=centro, origen_id="02|P1|10|talla|0", protocolo="02",
            participante="P1", visita="V1", visita_origen="10", variable="talla",
            valor="170", unidad="cm", referencia_alpha="sf_talla", fuente="alpha", importado_en=ahora,
        ),
        MedicionHistorica(
            centro_id=centro, origen_id="J2A-MC-GZVA|P1|10|talla|0", protocolo="J2A-MC-GZVA",
            participante="P1", visita="V1", visita_origen="10", variable="talla",
            valor="171", unidad="cm", referencia_alpha="sf_talla", fuente="alpha", importado_en=ahora,
        ),
    ])
    session.commit()
    raw = session.query(MedicionHistorica).filter_by(centro_id=centro).all()
    assert len(raw) == 4  # sin fusión física
    elegidas, conflictos = dedupe_mediciones_lectura(raw, canon="J2A-MC-GZVA")
    assert len([e for e in elegidas if e.variable == "peso"]) == 1
    assert len([e for e in elegidas if e.variable == "talla"]) == 2
    assert len(conflictos) == 1
    assert conflictos[0]["variable"] == "talla"

    hist = consultar(session, centro, "P1", "02")
    assert hist["protocolo"] == "J2A-MC-GZVA"
    assert len(hist["conflictos_identidad"]) == 1
    pesos = [m for m in hist["visitas"][0]["mediciones"] if m["variable"] == "peso"]
    assert len(pesos) == 1
    tallas = [m for m in hist["visitas"][0]["mediciones"] if m["variable"] == "talla"]
    assert len(tallas) == 2

    cob = cobertura(session, centro, "GZVA")
    assert cob["protocolo"] == "J2A-MC-GZVA"
    assert cob["resumen"]["pacientes"] == 1

    lista = listado_pacientes(session, centro, protocolo="02", q="P1")
    assert lista["total"] == 1
    assert lista["pacientes"][0]["protocolo"] == "J2A-MC-GZVA"

    p360 = paciente_360(session, centro, "P1", "GZVA")
    assert p360["protocolo"] == "J2A-MC-GZVA"
    assert p360["protocolo"] in p360["protocolos_disponibles"]
    assert len(p360["conflictos_identidad"]) == 1


def test_cambio_etiqueta_no_crea_origen_id_duplicado():
    session, centro, _ = _centro_con_j2a("C-OID")
    p1 = _paquete("V1", "77", "2026-10-07", "80", "120", basal=True)
    p1["protocolo"] = "02"
    importar_capturas(session, centro, [p1])
    p2 = _paquete("V1", "77", "2026-10-07", "80", "120", basal=True)
    p2["protocolo"] = "J2A-MC-GZVA"
    out = importar_capturas(session, centro, [p2])
    assert out["creados"] == 0
    assert out["sin_cambio"] == 4
    origenes = [f.origen_id for f in session.query(MedicionHistorica).filter_by(centro_id=centro)]
    assert len(origenes) == len(set(origenes))
    assert session.query(MedicionHistorica).filter_by(centro_id=centro).count() == 4


def test_fallback_semantico_no_crea_si_origen_id_legacy():
    """Aunque origen_id no esté en candidatos, reusa la fila alias por clave semántica."""
    session, centro, proto_id = _centro_con_j2a("C-SEM")
    ahora = _ahora()
    session.add(
        MedicionHistorica(
            centro_id=centro,
            origen_id="legacy|peso|sin-formato",
            protocolo="02",
            protocolo_id=proto_id,
            participante="P-SEM",
            visita="V1",
            visita_origen="901",
            variable="peso",
            valor="81.5",
            unidad="kg",
            unidad_canonica="kg",
            referencia_alpha="sf_peso",
            fuente="alpha",
            toma=None,
            importado_en=ahora,
        )
    )
    session.commit()
    paquete = _paquete("V1", "901", "2026-10-07", "81.5", "120", basal=True)
    paquete["protocolo"] = "J2A-MC-GZVA"
    paquete["participante"] = "P-SEM"
    out = importar_capturas(session, centro, [paquete])
    assert out["creados"] == 3  # PAS/PAD/FC nuevas; peso reutilizado
    pesos = session.query(MedicionHistorica).filter_by(centro_id=centro, variable="peso").all()
    assert len(pesos) == 1
    assert pesos[0].origen_id == "legacy|peso|sin-formato"
    assert out["sin_cambio"] >= 1


def test_reimport_con_mapa_toma_inflada_no_duplica_por_referencia():
    """Si el mapa asigna toma alta al mismo campo_id, reusa la fila por referencia_alpha."""
    session, centro, proto_id = _centro_con_j2a("C-REF")
    ahora = _ahora()
    session.add(
        MedicionHistorica(
            centro_id=centro,
            origen_id="02|P-REF|55|pa_sistolica|1",
            protocolo="02",
            protocolo_id=proto_id,
            participante="P-REF",
            visita="V1",
            visita_origen="55",
            variable="pa_sistolica",
            valor="120",
            unidad="mmHg",
            unidad_canonica="mmHg",
            hora="09:10",
            toma=1,
            referencia_alpha="campo-sist-real",
            fuente="alpha",
            importado_en=ahora,
        )
    )
    session.commit()
    paquete = {
        "protocolo": "J2A-MC-GZVA",
        "participante": "P-REF",
        "visita": "V1",
        "visita_id": "55",
        "fecha": "2026-10-07",
        "fuente": "alpha",
        "captura": {
            "formularios": [
                {
                    "nombre": "Signos vitales",
                    "tomas": [
                        {
                            "numero": 10,
                            "hora": "09:10",
                            "sistolica": "120",
                            "diastolica": "80",
                            "fc": "72",
                            "ids": ["h", "campo-sist-real", "d", "f"],
                        }
                    ],
                }
            ]
        },
    }
    out = importar_capturas(session, centro, [paquete])
    assert out["creados"] == 2  # diastólica y fc nuevas; sistólica reutilizada
    sist = session.query(MedicionHistorica).filter_by(centro_id=centro, variable="pa_sistolica").all()
    assert len(sist) == 1
    assert sist[0].origen_id == "02|P-REF|55|pa_sistolica|1"
    assert out["sin_cambio"] >= 1


def test_toma_none_y_cero_no_duplican_ni_en_lectura():
    session, centro, _ = _centro_con_j2a("C-TOMA")
    ahora = _ahora()
    session.add_all([
        MedicionHistorica(
            centro_id=centro, origen_id="02|P-T|10|peso|0", protocolo="02",
            participante="P-T", visita="V1", visita_origen="10", variable="peso",
            valor="80", unidad="kg", referencia_alpha="sf_peso", fuente="alpha",
            toma=0, importado_en=ahora,
        ),
        MedicionHistorica(
            centro_id=centro, origen_id="J2A-MC-GZVA|P-T|10|peso|0", protocolo="J2A-MC-GZVA",
            participante="P-T", visita="V1", visita_origen="10", variable="peso",
            valor="80", unidad="kg", referencia_alpha="sf_peso", fuente="alpha",
            toma=None, importado_en=ahora,
        ),
    ])
    session.commit()
    raw = session.query(MedicionHistorica).filter_by(centro_id=centro, variable="peso").all()
    elegidas, conflictos = dedupe_mediciones_lectura(raw, canon="J2A-MC-GZVA")
    assert len(elegidas) == 1
    assert conflictos == []

    p = _paquete("V1", "10", "2026-10-07", "80", "120", basal=True)
    p["protocolo"] = "GZVA"
    p["participante"] = "P-T"
    out = importar_capturas(session, centro, [p])
    assert out["creados"] == 3  # solo signos; peso sin_cambio vía origen/semántica
    assert session.query(MedicionHistorica).filter_by(centro_id=centro, variable="peso").count() == 2
