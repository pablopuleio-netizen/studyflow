"""Screening: encabezados con filas introductorias y cruces distinguibles."""

from app.clinical.screening import _fila_parece_encabezado, _localizar_encabezado, cruzar


def test_detecta_encabezado_tras_filas_introductorias():
    valores = [
        ["Screening CHAGAS", "", ""],
        ["Actualizado", "2026", ""],
        ["Nro", "Apellido y nombre", "Teléfono", "FCI"],
        ["1001", "Demo Uno", "11 1111", "Sí"],
    ]
    inicio, encabezados = _localizar_encabezado(valores, 8)
    assert inicio == 2
    assert _fila_parece_encabezado(encabezados)
    assert encabezados[0] == "Nro"


def test_cruce_distingue_id_nombre_y_filas_multiples():
    copia = {
        "filas": [
            {"hoja": "EASI 0020", "participante": "1001", "nombre": "Ana Demo", "fci": ["FCI: sí"], "nacimiento": "", "telefono": ""},
            {"hoja": "EASI 0020", "participante": "1002", "nombre": "Ana Demo", "fci": [], "nacimiento": "", "telefono": ""},
            {"hoja": "EASI 0020", "participante": "2002", "nombre": "Luis", "fci": [], "nacimiento": "", "telefono": ""},
            {"hoja": "EASI 0020", "participante": "2002", "nombre": "Luis Bis", "fci": [], "nacimiento": "", "telefono": ""},
        ]
    }
    unica = cruzar("EASI 0020", "1001", copia)
    assert unica["estado"] == "vinculada"
    por_nombre = cruzar("EASI 0020", "Ana Demo", copia)
    assert por_nombre["estado"] == "ambigua"
    assert "nombre" in por_nombre["detalle"].casefold()
    multiple = cruzar("EASI 0020", "2002", copia)
    assert multiple["estado"] == "ambigua"
    assert "múltiples" in multiple["detalle"].casefold() or "veces" in multiple["detalle"].casefold()
    sin_id = cruzar("EASI 0020", "", copia)
    assert sin_id["estado"] == "pendiente"
