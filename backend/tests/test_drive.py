import json

from app.calendar.google_client import READONLY_SCOPE
from app.drive.client import CALENDAR_TOKEN, MIME_SHEET, SCOPES, TOKEN, comparar, estado, filas_de_tabla, id_desde_enlace, resumir_documento


def test_calendar_sigue_en_solo_lectura():
    assert READONLY_SCOPE == "https://www.googleapis.com/auth/calendar.readonly"
    assert READONLY_SCOPE not in SCOPES


def test_drive_no_usa_el_token_de_calendar():
    assert TOKEN.name == "google_drive_token.json"
    assert TOKEN != CALENDAR_TOKEN
    resultado = estado()
    assert resultado["conectado"] is False
    assert "Drive" in resultado["mensaje"]


def test_token_vencido_no_figura_conectado(tmp_path):
    archivo = tmp_path / "drive.json"
    archivo.write_text(json.dumps({"scopes": list(SCOPES), "vencido": True}), encoding="utf-8")
    assert estado(archivo)["conectado"] is False


def test_extrae_y_no_aprueba_el_borrador():
    assert id_desde_enlace("https://docs.google.com/spreadsheets/d/abc123/edit") == "abc123"
    filas = filas_de_tabla([
        ["Procedimiento", "Orden", "Condición", "Instrucciones", "Dato fuente"],
        ["Electrocardiograma", "2", "presencial", "en ayunas", "Horario de realización del ECG"],
        ["Traslado", "1", "", "lo pide el coordinador", ""],
    ])
    alpha = ["Electrocardiograma", "Laboratorio"]
    resumen = resumir_documento("https://docs.google.com/spreadsheets/d/abc123/edit", {"id": "abc123", "mimeType": MIME_SHEET, "modifiedTime": "2026-11-29T00:00:00Z"}, [
        ["Procedimiento", "Orden", "Condición", "Instrucciones", "Dato fuente"],
        ["Electrocardiograma", "2", "presencial", "en ayunas", "Horario de realización del ECG"],
        ["Traslado", "1", "", "lo pide el coordinador", ""],
    ], alpha)
    assert resumen["aprobado"] is False
    assert resumen["impresion"] is False
    assert resumen["solo_drive"] == ["Traslado"]
    assert resumen["solo_alpha"] == ["Laboratorio"]
    assert filas[1]["procedimiento"] == "Traslado"


def test_documento_sin_acceso():
    try:
        resumir_documento("https://docs.google.com/spreadsheets/d/no/edit", {"acceso": "denegado", "mimeType": MIME_SHEET}, [], [])
        raise AssertionError("debía rechazar el acceso")
    except PermissionError:
        pass


def test_otro_centro_no_mezcla_formularios():
    centro_a = comparar([{"procedimiento": "Electrocardiograma", "orden": 1, "condicion": "", "instrucciones": "", "dato_fuente": ""}], ["Electrocardiograma"])
    centro_b = comparar([{"procedimiento": "Electrocardiograma", "orden": 1, "condicion": "", "instrucciones": "", "dato_fuente": ""}], ["Laboratorio"])
    assert centro_a["solo_alpha"] == []
    assert centro_b["solo_alpha"] == ["Laboratorio"]
