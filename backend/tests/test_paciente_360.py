"""Paciente 360° — listado, ficha, basal, telefónica, EA, PA múltiples."""

from datetime import datetime, timezone

from app.clinical.estadisticas import listado_pacientes, paciente_360
from app.clinical.historico import importar_capturas
from app.clinical.models import Centro
from tests.test_formularios import _session
from tests.test_estadisticas_auditoria_clinica import _paquete as _pkg_stats


def _centro(codigo="C-360"):
    session = _session()
    session.add(Centro(codigo=codigo, nombre="Centro", creado_en=datetime.now(timezone.utc)))
    session.commit()
    return session, session.query(Centro).filter_by(codigo=codigo).one().id


def _pkg(visita, visita_id, fecha, peso, sistolica, **kw):
    protocolo = kw.pop("protocolo", "GZVA")
    participante = kw.pop("participante", "STATS-001")
    fuente = kw.pop("fuente", "alpha")
    p = _pkg_stats(visita, visita_id, fecha, peso, sistolica, **kw)
    p["protocolo"] = protocolo
    p["participante"] = participante
    p["fuente"] = fuente
    return p


def test_listado_y_ficha_con_muchas_visitas_y_basal():
    session, centro = _centro("C-360A")
    paquetes = [
        _pkg("V1", "1", "2026-01-07", "80", "120", basal=True, fci="08:00"),
        _pkg("V2", "2", "2026-02-07", "81", "118", ea="No"),
        _pkg("V3", "3", "2026-03-07", "82", "122", ea="Sí"),
        _pkg("V4", "4", "2026-04-07", "79", "119"),
    ]
    # EA capturado vacío → ND (distinto a ausencia de formulario)
    paquetes[3]["captura"]["formularios"].append({
        "nombre": "Eventos Adversos",
        "campos": [{"id": "ea-4", "etiqueta": "El paciente tuvo algún evento adverso", "valor": ""}],
    })
    # talla para IMC derivado
    for p in paquetes:
        p["captura"]["formularios"][0]["campos"].append(
            {"id": f"t-{p['visita_id']}", "etiqueta": "Talla", "unidad": "cm", "valor": "170"}
        )
    importar_capturas(session, centro, paquetes)

    assert listado_pacientes(session, centro)["total"] == 0
    assert listado_pacientes(session, centro, protocolo="GZVA")["total"] == 1
    lista = listado_pacientes(session, centro, protocolo="GZVA", q="STATS-001")
    assert lista["total"] == 1
    row = lista["pacientes"][0]
    assert row["participante"] == "STATS-001"
    assert isinstance(row["protocolos"], list) and row["protocolo"] in row["protocolos"]
    assert row["ultimo_peso"] == "79"
    assert row["delta_peso_basal"] == -1.0
    assert row["hallazgos"] >= 0

    ficha = paciente_360(session, centro, "STATS-001", "GZVA")
    ids = {t["id"] for t in ficha["tarjetas"]}
    assert "peso" in ids and "imc" in ids and "pa_sistolica" in ids
    peso = next(t for t in ficha["tarjetas"] if t["id"] == "peso")
    assert peso["referencia"]["origen"] == "basal"
    assert peso["referencia"]["valor"] == "80"
    imc = next(t for t in ficha["tarjetas"] if t["id"] == "imc")
    assert imc["derivado"] is True
    ea = ficha["eventos_adversos"]["visitas"]
    estados = {(e["valor"], e["disponibilidad"]) for e in ea}
    assert ("No", "no") in estados
    assert ("Si", "si") in estados
    assert ("ND", "nd") in estados
    assert all(h.get("regla") != "ea_sin_cierre" for h in ficha["hallazgos"])
    assert len(ficha["timeline"]) == 4
    assert "protocolos_disponibles" in ficha
    assert ficha["protocolo"] in ficha["protocolos_disponibles"]


def test_sin_basal_usa_primer_registro_etiquetado():
    session, centro = _centro("C-360B")
    importar_capturas(session, centro, [
        _pkg("V1", "1", "2026-01-07", "80", "120"),
        _pkg("V2", "2", "2026-02-07", "85", "118"),
    ])
    ficha = paciente_360(session, centro, "STATS-001", "GZVA")
    peso = next(t for t in ficha["tarjetas"] if t["id"] == "peso")
    assert peso["referencia"]["origen"] == "primer_registro"
    assert peso["referencia"]["valor"] == "80"
    assert peso["delta"] == 5.0


def test_telefonica_no_parcial_por_falta_antropometria():
    session, centro = _centro("C-360T")
    p = {
        "protocolo": "GZVA",
        "participante": "TEL-001",
        "visita": "V-TEL",
        "visita_id": "tel1",
        "fecha": "2026-05-01",
        "rol_visita": "telefonica",
        "captura": {
            "formularios": [{
                "nombre": "Seguimiento telefónico",
                "campos": [{"id": "ea-t", "etiqueta": "El paciente tuvo algún evento adverso", "valor": "No"}],
            }],
        },
    }
    # Heurística EA busca "eventos adversos" en nombre
    p["captura"]["formularios"][0]["nombre"] = "Eventos Adversos telefónico"
    importar_capturas(session, centro, [p])
    ficha = paciente_360(session, centro, "TEL-001", "GZVA")
    assert ficha["timeline"][0]["captura"] == "completa"


def test_multiples_tomas_pa_sin_promedio():
    session, centro = _centro("C-360P")
    p = _pkg("V1", "1", "2026-01-07", "80", "120", basal=True)
    p["captura"]["formularios"][1]["tomas"] = [
        {"numero": 1, "hora": "09:00", "sistolica": "120", "diastolica": "80", "fc": "70", "posicion": "sentado",
         "ids": ["h1", "s1", "d1", "f1"]},
        {"numero": 2, "hora": "09:05", "sistolica": "118", "diastolica": "78", "fc": "72", "posicion": "sentado",
         "ids": ["h2", "s2", "d2", "f2"]},
        {"numero": 3, "hora": "09:10", "sistolica": "130", "diastolica": "85", "fc": "74", "posicion": "pie",
         "ids": ["h3", "s3", "d3", "f3"]},
    ]
    importar_capturas(session, centro, [p])
    ficha = paciente_360(session, centro, "STATS-001", "GZVA")
    serie = ficha["series"]["pa_sistolica"]
    assert len(serie) == 3
    assert {s.get("posicion") for s in serie} == {"sentado", "pie"}
    assert [s["valor"] for s in serie] == ["120", "118", "130"]


def test_una_visita_parcial_y_correccion():
    session, centro = _centro("C-360C")
    parcial = {
        "protocolo": "GZVA",
        "participante": "PAR-001",
        "visita": "V1",
        "visita_id": "p1",
        "fecha": "2026-06-01",
        "captura": {
            "formularios": [{
                "nombre": "Signos vitales",
                "tomas": [{"numero": 1, "hora": "10:00", "sistolica": "125", "diastolica": "82", "fc": "68",
                           "ids": ["h", "s", "d", "f"]}],
            }],
        },
    }
    importar_capturas(session, centro, [parcial])
    ficha = paciente_360(session, centro, "PAR-001", "GZVA")
    assert ficha["timeline"][0]["captura"] == "parcial"
    assert any(t["id"] == "pa_sistolica" for t in ficha["tarjetas"])
    assert not any(t["id"] == "peso" for t in ficha["tarjetas"])

    importar_capturas(session, centro, [
        {**parcial, "captura": {
            "formularios": parcial["captura"]["formularios"] + [{
                "nombre": "Datos Antropométricos",
                "campos": [{"id": "pw", "etiqueta": "Peso", "unidad": "kg", "valor": "77"}],
            }],
        }},
    ])
    # Corrección PAS
    corregida = {
        "protocolo": "GZVA",
        "participante": "PAR-001",
        "visita": "V1",
        "visita_id": "p1",
        "fecha": "2026-06-01",
        "captura": {
            "formularios": [{
                "nombre": "Signos vitales",
                "tomas": [{"numero": 1, "hora": "10:00", "sistolica": "124", "diastolica": "82", "fc": "68",
                           "ids": ["h", "s", "d", "f"]}],
            }, {
                "nombre": "Datos Antropométricos",
                "campos": [{"id": "pw", "etiqueta": "Peso", "unidad": "kg", "valor": "77"}],
            }],
        },
    }
    out = importar_capturas(session, centro, [corregida])
    assert out["revisiones"] >= 1
    ficha2 = paciente_360(session, centro, "PAR-001", "GZVA")
    assert ficha2["timeline"][0]["captura"] == "completa"
    pas = next(t for t in ficha2["tarjetas"] if t["id"] == "pa_sistolica")
    assert pas["ultimo"]["valor"] == "124"


def test_busqueda_usa_catalogo_del_protocolo():
    from app.clinical.catalogo_alpha import buscar

    session, centro = _centro("C-360CAT")
    yqaa = _pkg("V1", "1", "2026-01-07", "80", "120", protocolo="YQAA", participante="YQ-1")
    yqaa["protocolo_alpha_id"] = "35"
    yqaa["protocolo_etiqueta_alpha"] = "J7C-MC-YQAA"
    otro = _pkg("V1", "9", "2026-01-08", "70", "110", protocolo="OTRO", participante="OT-9")
    importar_capturas(session, centro, [yqaa, otro])

    hits = buscar(session, centro, "J7C-MC-YQAA")
    assert hits and hits[0]["alpha_id"] == "35"
    assert hits[0]["codigo"] == "YQAA"
    assert hits[0]["etiqueta"] == "J7C-MC-YQAA"
    lista = listado_pacientes(session, centro, q="YQAA")
    assert [p["participante"] for p in lista["pacientes"]] == ["YQ-1"]
    assert lista["pacientes"][0]["protocolo"] == "YQAA"


def test_listado_muestra_el_nombre_si_el_id_lo_trae(monkeypatch):
    def indice(*, permitir_red=False):
        return {"20002": "Perez Ana"}, {"perez ana": {"20002"}}

    monkeypatch.setattr("app.clinical.estadisticas._nombres_screening", indice)
    session, centro = _centro("C-360NOM2")
    importar_capturas(session, centro, [
        _pkg("V1", "1", "2026-03-01", "80", "120", protocolo="NOM", participante="PROTO-10001-20002"),
        _pkg("V1", "2", "2026-03-01", "70", "110", protocolo="NOM", participante="PROTO-10001-30003"),
    ])
    lista = listado_pacientes(session, centro, protocolo="NOM")
    por_id = {fila["participante"]: fila["nombre"] for fila in lista["pacientes"]}
    assert por_id["PROTO-10001-20002"] == "Perez Ana"
    assert por_id["PROTO-10001-30003"] is None
    buscada = listado_pacientes(session, centro, q="Perez")
    assert [fila["participante"] for fila in buscada["pacientes"]] == ["PROTO-10001-20002"]


def test_cola_del_id_trae_nombre_y_protocolo(monkeypatch):
    from app.clinical.estadisticas import enriquecer_catalogo

    def indice(*, permitir_red=False):
        return {"arg001-005": "Perez Ana"}, {}, {"arg001-005": "BI 1378-0023"}

    monkeypatch.setattr("app.clinical.estadisticas._nombres_screening", indice)
    session, centro = _centro("C-360BI")
    importar_capturas(session, centro, [
        _pkg("V1", "1", "2026-03-09", "80", "120", protocolo="16", participante="1378-0023-ARG001-005"),
    ])
    lista = listado_pacientes(session, centro, protocolo="16")
    assert lista["pacientes"][0]["nombre"] == "Perez Ana"
    catalogo = enriquecer_catalogo(session, centro, [{"codigo": "16", "etiqueta": "Boehringer Ingelheim"}])
    assert catalogo[0]["nombre_completo"] == "BI 1378-0023"


def test_catalogo_nombra_el_numero_de_alpha():
    from app.clinical.catalogo_alpha import buscar, registrar

    session, centro = _centro("C-360NOM")
    fila = _pkg("V1", "1", "2026-02-01", "80", "120", protocolo="20", participante="P-20")
    fila["protocolo_alpha_id"] = "20"
    fila["protocolo_etiqueta_alpha"] = "J2O-MC-EKBG"
    importar_capturas(session, centro, [fila])
    registrar(session, centro, codigo="20", alpha_id="20", etiqueta="20")

    hits = buscar(session, centro, "J2O")
    assert hits and hits[0]["codigo"] == "20"
    assert hits[0]["etiqueta"] == "J2O-MC-EKBG"
