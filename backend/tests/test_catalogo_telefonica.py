"""Regresión: TELEFONICA suelta es modalidad de la visita abierta, no sección nueva."""

from app.clinical.catalogo_sync import _encabezado, _secciones_de_lineas


def _por_alias(secciones: list[dict]) -> dict[str, dict]:
    return {item["alias"]: item for item in secciones}


def test_telefonica_suelta_queda_en_la_visita_numerada():
    lineas = [
        "VISITA 4:",
        "EA/EAS/EAEI/EP",
        "CUSTIONARIOS: KCCQ, PGI-S, HCRU,",
        "CONSULTA, MED. CONCOMIT, PESO, EXAMEN FISICO Y CLÍNICO (si aplica), SIGNOS VITALES",
        "CLASIFICACION NYHA",
        "ECG",
        "LABO (CKD-EPI cr con TFGe, NT-proPNB hsTnT) aldosterona,",
        "MUESTRAS FUTURAS SOLO SI FIRMÓ (CONGELADO)",
        "ORINA y PRUEBA DE embarazo EN LABO",
        "PRUEBA DE CORTISOL ANTES DE LAS 9:00",
        "COMPLIACE",
        "IWRS/ DISPENSA",
        "TOMA DE IP EN LA CLÍNICA (24HS DESPUES DE LA ÚLTIMA DOSIS)",
        "VISITA 5:",
        "TELEFONICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
        "VISITA 6:",
        "EA/EAS/EAEI/EP",
        "CUSTIONARIOS: KCCQ (tablet), PGI-S (tablet), HCRU (interrogatorio)",
        "CONSULTA, MED. CONCOMIT, PESO, EXAMEN FISICO Y CLÍNICO (si aplica), SIGNOS VITALES",
        "CLASIFICACION NYHA",
        "ECG : SOLO EN CASO DE SINTOMAS CARDIACOS (trast del ritmo o isq).",
        "LABO (CKD-EPI cr con TFGe, NT-proPNB hsTnT) aldosterona,",
        "MUESTRAS FUTURAS SOLO SI FIRMÓ (CONGELADO)",
        "ORINA y PRUEBA DE embarazo EN LABO",
        "PRUEBA DE CORTISOL (antes de las 9hs)",
        "COMPLIACE",
        "IWRS/ DISPENSA",
        "TOMA DE IP EN LA CLÍNICA (24HS DESPUES DE LA ÚLTIMA DOSIS)",
        "VISITA 7:",
        "TELEFÓNICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
        "VISITA 8",
        "EA/EAS/EAEI/EP",
        "CUSTIONARIOS: KCCQ (tablet), PGI-S (tablet), HCRU (interrogatorio)",
        "CONSULTA, MED. CONCOMIT, PESO, EXAMEN FISICO Y CLÍNICO (si aplica), SIGNOS VITALES",
        "CLASIFICACION NYHA",
        "ECG",
        "LABO (CKD-EPI cr con TFGe, NT-) aldosterona,",
        "ORINA y PRUEBA DE embarazo EN LABO",
        "MUESTRAS FUTURAS SOLO SI FIRMÓ (CONGELADO)",
        "COMPLIACE",
        "IWRS/ DISPENSA",
        "TOMA DE IP EN LA CLÍNICA (24HS DESPUES DE LA ÚLTIMA DOSIS)",
        "VISITA 9:",
        "TELEFONICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
    ]
    secciones = _secciones_de_lineas("Protocolo EASI 0020 esquema de visitas.docx", lineas)
    por = _por_alias(secciones)

    assert "TELEFONICA" not in por
    assert len(por["V4"]["lineas"]) == 12
    assert len(por["V6"]["lineas"]) == 12
    assert len(por["V8"]["lineas"]) == 11
    for alias in ("V5", "V7", "V9"):
        assert por[alias]["lineas"] == ["CONSULTA", "EA/EAS/EAEI/EP"]
        assert "TELEFONICA" in por[alias]["seccion"].upper().replace("Ó", "O")
    assert _encabezado("TELEFONICA") is None
    assert _encabezado("TELEFÓNICA") is None
    assert _encabezado("TELEFONICAS") is None


def test_encabezado_telefonico_con_rango_sigue_siendo_seccion():
    encabezado = _encabezado("Visita 7 a visita 9: TELEFÓNICAS")
    assert encabezado == {"alias": "V7", "desde": 7, "hasta": 9}
    secciones = _secciones_de_lineas(
        "Protocolo AMBITION 7 esquema de visitas.docx",
        [
            "Visita 7 a visita 9: TELEFÓNICAS",
            "CONSULTA telefonica",
            "EA",
            "Visita 10:",
            "CONSULTA presencial",
        ],
    )
    por = _por_alias(secciones)
    assert por["V7"]["desde"] == 7 and por["V7"]["hasta"] == 9
    assert por["V7"]["lineas"] == ["CONSULTA telefonica", "EA"]
    assert por["V10"]["lineas"] == ["CONSULTA presencial"]
