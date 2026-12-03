from datetime import datetime, timezone

from app.clinical.historico import cerrar_visita, consultar, encolar, importar_capturas, tomar_siguiente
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
            "evolucionLibre": {"capturado": True, "texto": "no debe guardarse"},
        },
    }


def test_guarda_inicio_y_fin_del_consentimiento():
    session, centro = _centro()
    paquete = _paquete("V1", "9001", "2026-10-07", "80", "120")
    paquete["captura"]["formularios"].append({
        "nombre": "Proceso de toma del consentimiento informado",
        "campos": [
            {"id": "sf_ini", "etiqueta": "Horario de inicio de lectura del consentimiento", "valor": "2026-10-07T08:12:00"},
            {"id": "sf_fin", "etiqueta": "Horario de fin del proceso de toma del consentimiento informado", "valor": "08:40"},
        ],
    })
    importar_capturas(session, centro, [paquete])
    vista = consultar(session, centro, "FICTICIO-001", "GZVA")
    por_variable = {item["variable"]: item for item in vista["visitas"][0]["mediciones"]}
    assert por_variable["consentimiento_inicio"]["hora"] == "08:12"
    assert por_variable["consentimiento_fin"]["valor"] == "08:40"
    assert por_variable["consentimiento_inicio"]["referencia_alpha"] == "sf_ini"


def test_guarda_horarios_y_eventos_adversos_activos():
    session, centro = _centro()
    paquete = _paquete("V1", "9001", "2026-10-07", "80", "120")
    paquete["captura"]["formularios"].extend([
        {"nombre": "Electrocardiograma", "campos": [{"id": "sf_ecg", "etiqueta": "Hora del ECG", "valor": "10:15"}]},
        {"nombre": "Eventos Adversos", "campos": [{"id": "sf_ea", "etiqueta": "Eventos adversos activos", "valor": "No"}]},
    ])
    importar_capturas(session, centro, [paquete])
    por_variable = {item["variable"]: item for item in consultar(session, centro, "FICTICIO-001", "GZVA")["visitas"][0]["mediciones"]}
    assert por_variable["horario"]["hora"] == "10:15"
    assert por_variable["horario"]["seccion"].startswith("Electrocardiograma")
    assert por_variable["eventos_adversos"]["valor"] == "No"


def test_dos_visitas_reimportacion_y_correccion():
    session, centro = _centro()
    primero = importar_capturas(session, centro, [
        _paquete("V1", "9001", "2026-10-07", "80", "120", basal=True),
        _paquete("V2", "9002", "2026-11-07", "81", "118"),
    ])
    assert primero == {"creados": 8, "actualizados": 0, "omitidos": 0}
    otra = importar_capturas(session, centro, [_paquete("V1", "9001", "2026-10-07", "80", "120", basal=True)])
    assert otra["creados"] == 0
    assert otra["actualizados"] == 4
    assert session.query(MedicionHistorica).count() == 8
    corregida = importar_capturas(session, centro, [_paquete("V1", "9001", "2026-10-07", "79.5", "122", basal=True)])
    assert corregida["actualizados"] == 4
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
    avance = cerrar_visita(session, centro, "GZVA", "FICTICIO-001", "9002", "error", "sesion_vencida")
    assert avance["texto"] == "0 de 2 visitas capturadas"
    assert session.query(MedicionHistorica).count() == 8
