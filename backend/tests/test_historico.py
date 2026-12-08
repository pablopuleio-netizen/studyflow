from datetime import datetime, timezone

from app.clinical.historico import (
    cerrar_visita,
    consultar,
    encolar,
    importar_capturas,
    mediciones_de_captura,
    mediciones_por_mapa,
    tomar_siguiente,
)
from app.clinical.models import Centro, MedicionHistorica
from tests.test_formularios import _session


def _centro():
    session = _session()
    session.add(Centro(codigo="C-H", nombre="Centro", creado_en=datetime.now(timezone.utc)))
    session.commit()
    return session, session.query(Centro).one().id


def _paquete(visita, visita_id, fecha, peso, sistolica, basal=False):
    return {
        "protocolo": "GZVA",
        "participante": "FICTICIO-001",
        "visita": visita,
        "visita_id": visita_id,
        "fecha": fecha,
        "basal": basal,
        "captura": {
            "formularios": [
                {
                    "nombre": "Datos Antropométricos",
                    "campos": [{"id": "sf_peso", "etiqueta": "Peso", "unidad": "kg", "valor": peso}],
                },
                {
                    "nombre": "Signos vitales",
                    "tomas": [{"numero": 1, "hora": "09:10", "sistolica": sistolica, "diastolica": "80", "fc": "72", "ids": ["sf_h", "sf_s", "sf_d", "sf_fc"]}],
                },
            ],
            "evolucionLibre": {"capturado": True, "texto": "reconsentimiento firmado — no debe guardarse"},
        },
    }


def test_guarda_solo_inicio_del_consentimiento_y_otros_fci():
    session, centro = _centro()
    paquete = _paquete("V1", "9001", "2026-10-07", "80", "120")
    paquete["captura"]["formularios"].extend([
        {
            "nombre": "Proceso de toma del consentimiento informado",
            "campos": [
                {"id": "sf_ini", "etiqueta": "Horario de inicio de lectura del consentimiento", "valor": "2026-10-07T08:12:00"},
                {"id": "sf_fin", "etiqueta": "Horario de fin del proceso de toma del consentimiento informado", "valor": "08:40"},
            ],
        },
        {
            "nombre": "FCI de extensión",
            "campos": [
                {"id": "sf_ini2", "etiqueta": "Horario de inicio de lectura del consentimiento", "valor": "09:05"},
            ],
        },
    ])
    importar_capturas(session, centro, [paquete])
    mediciones = consultar(session, centro, "FICTICIO-001", "GZVA")["visitas"][0]["mediciones"]
    inicios = [item for item in mediciones if item["variable"] == "consentimiento_inicio"]
    assert sorted((item["toma"], item["hora"], item["referencia_alpha"]) for item in inicios) == [
        (1, "08:12", "sf_ini"),
        (2, "09:05", "sf_ini2"),
    ]
    assert all(item["variable"] != "consentimiento_fin" for item in mediciones)


def test_ea_si_no_nd_y_sin_horario_generico():
    session, centro = _centro()
    paquete = _paquete("V1", "9001", "2026-10-07", "80", "120")
    paquete["captura"]["formularios"].extend([
        {"nombre": "Electrocardiograma", "campos": [{"id": "sf_ecg", "etiqueta": "Hora del ECG", "valor": "10:15"}]},
        {"nombre": "Eventos Adversos", "campos": [{"id": "sf_ea", "etiqueta": "El paciente tuvo algún evento adverso", "valor": "No"}]},
    ])
    importar_capturas(session, centro, [paquete])
    v1 = {item["variable"]: item for item in consultar(session, centro, "FICTICIO-001", "GZVA")["visitas"][0]["mediciones"]}
    assert "horario" not in v1
    assert v1["eventos_adversos"]["valor"] == "No"
    assert v1["eventos_adversos"]["disponibilidad"] == "no"

    si = _paquete("V2", "9002", "2026-11-07", "81", "118")
    si["captura"]["formularios"].append(
        {"nombre": "Eventos Adversos", "campos": [{"id": "sf_ea2", "etiqueta": "El paciente tuvo algún evento adverso", "valor": "Sí"}]}
    )
    importar_capturas(session, centro, [si])
    por_variable = {item["variable"]: item for item in consultar(session, centro, "FICTICIO-001", "GZVA")["visitas"][1]["mediciones"]}
    assert por_variable["eventos_adversos"]["valor"] == "Si"
    assert por_variable["eventos_adversos"]["disponibilidad"] == "si"
    assert por_variable["eventos_adversos"]["referencia_alpha"] == "sf_ea2"


def test_mediciones_de_captura_no_lee_evolucion_ni_fin():
    captura = {
        "formularios": [
            {
                "nombre": "Proceso de toma del consentimiento informado",
                "campos": [
                    {"id": "a", "etiqueta": "Horario de inicio de lectura del consentimiento", "valor": "08:00"},
                    {"id": "b", "etiqueta": "Horario de fin del proceso", "valor": "08:30"},
                ],
            }
        ],
        "evolucionLibre": {"texto": "reconsentimiento"},
    }
    items = mediciones_de_captura(captura)
    assert len(items) == 1
    assert items[0]["variable"] == "consentimiento_inicio"
    assert items[0]["toma"] == 1


def test_dos_visitas_reimportacion_y_correccion():
    session, centro = _centro()
    primero = importar_capturas(session, centro, [
        _paquete("V1", "9001", "2026-10-07", "80", "120", basal=True),
        _paquete("V2", "9002", "2026-11-07", "81", "118"),
    ])
    assert primero == {"creados": 8, "actualizados": 0, "omitidos": 0, "revisiones": 0, "sin_cambio": 0, "conflictos": 0}
    otra = importar_capturas(session, centro, [_paquete("V1", "9001", "2026-10-07", "80", "120", basal=True)])
    assert otra["creados"] == 0
    assert otra["actualizados"] == 0
    assert otra["sin_cambio"] == 4
    assert otra["revisiones"] == 0
    assert session.query(MedicionHistorica).count() == 8
    corregida = importar_capturas(session, centro, [_paquete("V1", "9001", "2026-10-07", "79.5", "122", basal=True)])
    # Solo cambian peso y PAS; PAD/FC idénticos → sin_cambio.
    assert corregida["actualizados"] == 2
    assert corregida["revisiones"] == 2
    assert corregida["sin_cambio"] == 2
    assert session.query(MedicionHistorica).count() == 8
    vista = consultar(session, centro, "FICTICIO-001", "GZVA")
    v1, v2 = vista["visitas"]
    peso1 = next(item for item in v1["mediciones"] if item["variable"] == "peso")
    peso2 = next(item for item in v2["mediciones"] if item["variable"] == "peso")
    pas = [item for item in v1["mediciones"] if item["variable"] == "pa_sistolica"]
    assert peso1["valor"] == "79.5"
    assert peso1["basal"] == "79.5"
    assert peso2["anterior"] == "79.5"
    assert peso2["basal"] == "79.5"
    assert len(pas) == 1
    assert pas[0]["hora"] == "09:10"
    assert pas[0]["referencia_alpha"] == "sf_s"
    assert all("evolucion" not in item["variable"] for visita in vista["visitas"] for item in visita["mediciones"])


def test_dos_usuarios_parcial_edicion_y_captura_tardia():
    session, centro = _centro()
    tarde = "2026-11-29T15:00:00+00:00"
    reciente = "2026-11-29T18:00:00+00:00"
    gaby = _paquete("V1", "9001", "2026-10-07", "80", "120", basal=True)
    gaby["observado_en"] = tarde
    gaby["capturado_por"] = 7
    gaby["captura"]["formularios"] = [gaby["captura"]["formularios"][0]]
    gaby["captura"]["formularios"][0]["campos"].append({"id": "sf_talla", "etiqueta": "Talla", "valor": "190", "guardado": False})
    importar_capturas(session, centro, [gaby])
    v2 = _paquete("V2", "9002", "2026-11-07", "81", "118")
    v2["observado_en"] = reciente
    v2["capturado_por"] = 8
    importar_capturas(session, centro, [v2])
    repetida = _paquete("V1", "9001", "2026-10-07", "80", "120", basal=True)
    repetida["observado_en"] = tarde
    repetida["capturado_por"] = 8
    importar_capturas(session, centro, [repetida])
    vieja = _paquete("V1", "9001", "2026-10-07", "70", "100", basal=True)
    vieja["observado_en"] = "2026-11-29T12:00:00+00:00"
    assert importar_capturas(session, centro, [vieja])["omitidos"] == 4
    filas = session.query(MedicionHistorica).filter_by(visita_origen="9001").all()
    assert len(filas) == 4
    assert next(fila.capturado_por for fila in filas if fila.variable == "peso") == 8
    assert session.query(MedicionHistorica).filter_by(variable="talla").count() == 0
    peso = next(fila for fila in filas if fila.variable == "peso")
    assert peso.valor == "80"
    visitas = encolar(session, centro, "GZVA", "FICTICIO-001", [
        {"visita": "V1", "visita_id": "9001", "fecha": "2026-10-07"},
        {"visita": "V2", "visita_id": "9002", "fecha": "2026-11-07", "modificado": reciente},
    ])
    assert visitas["total"] == 2
    tomada = tomar_siguiente(session, centro, "GZVA", "FICTICIO-001")
    assert tomada["visita_id"] == "9002"
    otra = encolar(session, centro, "GZVA", "FICTICIO-001", [{"visita": "V1", "visita_id": "9001"}])
    assert otra["reutilizada"] is True
    avance = cerrar_visita(session, centro, "GZVA", "FICTICIO-001", "9002", "error", "sesion_perdida")
    assert avance["texto"] == "0 de 2 visitas capturadas"
    assert session.query(MedicionHistorica).count() == 8


def _mapa_gzva():
    return [
        {"variable": "peso", "toma": None, "campo_id": "map_peso", "formulario": "Datos Antropométricos"},
        {"variable": "talla", "toma": None, "campo_id": "map_talla", "formulario": "Datos Antropométricos"},
        {"variable": "pa_sistolica", "toma": 1, "campo_id": "map_s1", "formulario": "Signos vitales"},
        {"variable": "pa_diastolica", "toma": 1, "campo_id": "map_d1", "formulario": "Signos vitales"},
        {"variable": "fc", "toma": 1, "campo_id": "map_f1", "formulario": "Signos vitales"},
        {"variable": "hora", "toma": 1, "campo_id": "map_h1", "formulario": "Signos vitales"},
        {"variable": "consentimiento_inicio", "toma": 1, "campo_id": "map_fci", "formulario": "Proceso de toma del consentimiento informado"},
        {"variable": "eventos_adversos", "toma": None, "campo_id": "map_ea", "formulario": "Eventos Adversos"},
    ]


def test_mediciones_por_mapa_usa_campo_id_y_adjunta_hora():
    captura = {
        "formularios": [
            {
                "nombre": "Datos Antropométricos",
                "campos": [
                    {"id": "map_peso", "etiqueta": "Otro", "valor": "82.5"},
                    {"id": "map_talla", "etiqueta": "X", "valor": "175"},
                    {"id": "sf_peso", "etiqueta": "Peso", "valor": "99"},
                ],
            },
            {
                "nombre": "Signos vitales",
                "tomas": [{
                    "numero": 1,
                    "hora": "2026-10-07T09:15:00",
                    "sistolica": "130",
                    "diastolica": "85",
                    "fc": "70",
                    "ids": ["map_h1", "map_s1", "map_d1", "map_f1"],
                }],
            },
            {
                "nombre": "Proceso de toma del consentimiento informado",
                "campos": [
                    {"id": "map_fci", "etiqueta": "cualquiera", "valor": "08:05"},
                    {"id": "map_fin", "etiqueta": "Horario de fin", "valor": "08:40"},
                ],
            },
            {
                "nombre": "Eventos Adversos",
                "campos": [{"id": "map_ea", "etiqueta": "tuvo", "valor": "Sí"}],
            },
        ],
    }
    items = mediciones_por_mapa(captura, _mapa_gzva())
    por = {item["variable"]: item for item in items}
    assert por["peso"]["valor"] == "82.5"
    assert por["peso"]["referencia_alpha"] == "map_peso"
    assert por["pa_sistolica"]["hora"] == "09:15"
    assert por["pa_sistolica"]["toma"] == 1
    assert por["consentimiento_inicio"]["hora"] == "08:05"
    assert por["eventos_adversos"]["valor"] == "Si"
    assert "hora" not in por


def test_mediciones_sin_mapa_cae_a_heuristica():
    captura = {
        "formularios": [
            {
                "nombre": "Datos Antropométricos",
                "campos": [{"id": "sf_peso", "etiqueta": "Peso", "valor": "80"}],
            },
            {
                "nombre": "Signos vitales",
                "tomas": [{"numero": 1, "hora": "09:10", "sistolica": "120", "diastolica": "80", "fc": "72", "ids": ["h", "s", "d", "f"]}],
            },
        ],
    }
    items = mediciones_de_captura(captura, None)
    assert {i["variable"] for i in items} == {"peso", "pa_sistolica", "pa_diastolica", "fc"}
    assert next(i for i in items if i["variable"] == "peso")["referencia_alpha"] == "sf_peso"


def test_mapa_parcial_completa_con_heuristica_fci_y_ea():
    """Mapa solo tiene PA; FCI/EA siguen por etiqueta."""
    mapa = [
        {"variable": "pa_sistolica", "toma": 1, "campo_id": "map_s1", "formulario": "Signos vitales"},
        {"variable": "pa_diastolica", "toma": 1, "campo_id": "map_d1", "formulario": "Signos vitales"},
        {"variable": "fc", "toma": 1, "campo_id": "map_f1", "formulario": "Signos vitales"},
        {"variable": "hora", "toma": 1, "campo_id": "map_h1", "formulario": "Signos vitales"},
    ]
    captura = {
        "formularios": [
            {
                "nombre": "Datos Antropométricos",
                "campos": [{"id": "sf_peso", "etiqueta": "Peso", "valor": "80"}],
            },
            {
                "nombre": "Signos vitales",
                "tomas": [{
                    "numero": 1,
                    "hora": "09:10",
                    "sistolica": "120",
                    "diastolica": "80",
                    "fc": "72",
                    "ids": ["map_h1", "map_s1", "map_d1", "map_f1"],
                }],
            },
            {
                "nombre": "Proceso de toma del consentimiento informado",
                "campos": [{"id": "sf_ini", "etiqueta": "Horario de inicio de lectura del consentimiento", "valor": "08:00"}],
            },
            {
                "nombre": "Eventos Adversos",
                "campos": [{"id": "sf_ea", "etiqueta": "El paciente tuvo algún evento adverso", "valor": "Sí"}],
            },
        ],
    }
    items = mediciones_de_captura(captura, mapa)
    por = {item["variable"]: item for item in items}
    assert por["pa_sistolica"]["referencia_alpha"] == "map_s1"
    assert por["peso"]["referencia_alpha"] == "sf_peso"
    assert por["consentimiento_inicio"]["referencia_alpha"] == "sf_ini"
    assert por["eventos_adversos"]["valor"] == "Si"


def test_mapa_ignora_etiqueta_engañosa_si_hay_campo_id():
    """Sin mapa el campo 'Peso' heurístico ganaría; con mapa solo el id mapeado."""
    captura = {
        "formularios": [
            {
                "nombre": "Datos Antropométricos",
                "campos": [
                    {"id": "map_peso", "etiqueta": "Valor especial", "valor": "77"},
                    {"id": "otro", "etiqueta": "Peso", "valor": "50"},
                ],
            },
        ],
    }
    mapa = [{"variable": "peso", "toma": None, "campo_id": "map_peso", "formulario": "Datos Antropométricos"}]
    items = mediciones_de_captura(captura, mapa)
    pesos = [i for i in items if i["variable"] == "peso"]
    assert len(pesos) == 1
    assert pesos[0]["valor"] == "77"
    assert pesos[0]["referencia_alpha"] == "map_peso"
