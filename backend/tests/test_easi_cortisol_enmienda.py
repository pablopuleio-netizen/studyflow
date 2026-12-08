"""Regla de cortisol §5.2.5.1 solo para EASI 1378-0020 (Enmienda 4.0)."""

from app.clinical.caratula import (
    EASI_1378_0020_CENTRAL,
    EASI_1378_0020_LOCAL,
    EASI_1378_0020_REF,
    _ajustar_nombres_cortisol_easi_0020,
    _es_easi_1378_0020,
    _guia,
)
from app.clinical.catalogo_sync import _secciones_de_lineas, notas_protocolo


def test_identifica_solo_1378_0020():
    assert _es_easi_1378_0020("EASI 0020")
    assert _es_easi_1378_0020("EASI-BIPI 0020")
    assert _es_easi_1378_0020("1378-0020")
    assert _es_easi_1378_0020("EASI 1378-0020")
    assert _es_easi_1378_0020("EASI")
    assert not _es_easi_1378_0020("EASI 1378-0018")
    assert not _es_easi_1378_0020("EASI - 0041")
    assert not _es_easi_1378_0020("EASI 1378-0023")
    assert not _es_easi_1378_0020("MK")


def test_v3_v4_reemplazan_corte_09_por_ventana_despertar():
    crudos = [
        "EA/EAS/EAEI/EP",
        "LABO (CKD-EPI)",
        "PRUEBA DE CORTISOL (antes de las 9hs)",
        "COMPLIACE",
    ]
    for visita in ("V3", "V4"):
        nombres = _ajustar_nombres_cortisol_easi_0020("EASI 0020", visita, crudos)
        assert EASI_1378_0020_LOCAL in nombres
        assert EASI_1378_0020_REF in EASI_1378_0020_LOCAL
        assert not any("antes de las 9" in n.casefold() or "9:00" in n for n in nombres)
        assert sum(1 for n in nombres if "cortisol local" in n.casefold()) == 1


def test_v6_v10_cortisol_entra_en_labo_sin_segunda_extraccion():
    crudos = [
        "EA/EAS/EAEI/EP",
        "LABO (CKD-EPI cr con TFGe, NT-proPNB hsTnT) aldosterona,",
        "ORINA y PRUEBA DE embarazo EN LABO",
        "PRUEBA DE CORTISOL ANTES DE LAS 9:00",
        "COMPLIACE",
    ]
    for visita in ("V6", "V10"):
        nombres = _ajustar_nombres_cortisol_easi_0020("EASI 0020", visita, list(crudos))
        assert len([n for n in nombres if n.upper().startswith("LABO")]) == 1
        labo = next(n for n in nombres if n.upper().startswith("LABO"))
        assert EASI_1378_0020_CENTRAL in labo
        assert EASI_1378_0020_REF in labo
        assert not any(_linea_es_solo_cortisol_09(n) for n in nombres)
        assert len(nombres) == len(crudos) - 1


def _linea_es_solo_cortisol_09(texto: str) -> bool:
    bajo = texto.casefold()
    return "cortisol" in bajo and "labo" not in bajo and ("9" in bajo or "antes" in bajo)


def test_v11_no_cambia_y_0018_0041_no_aplican():
    v11 = ["CONSULTA", "EA/EAS/EAEI/EP"]
    assert _ajustar_nombres_cortisol_easi_0020("EASI 0020", "V11", v11) == v11
    con_cortisol = ["LABO", "PRUEBA DE CORTISOL (antes de las 9hs)"]
    assert _ajustar_nombres_cortisol_easi_0020("EASI 1378-0018", "V6", con_cortisol) == con_cortisol
    assert _ajustar_nombres_cortisol_easi_0020("EASI - 0041", "V4", con_cortisol) == con_cortisol


def test_guia_expone_regla_en_procedimientos_e_items():
    procs = [
        {"orden": 1, "nombre": "LABO (CKD-EPI)", "condicion": ""},
        {"orden": 2, "nombre": "PRUEBA DE CORTISOL (antes de las 9hs)", "condicion": ""},
    ]
    v4 = _guia("", procs, "audit", visita="V4", codigo="EASI 0020")
    assert EASI_1378_0020_LOCAL in v4["procedimientos"]
    assert v4["procedimientos"] == [item["nombre"] for item in v4["items"]]
    v6 = _guia("", procs, "audit", visita="V6", codigo="1378-0020")
    assert len(v6["procedimientos"]) == 1
    assert EASI_1378_0020_CENTRAL in v6["procedimientos"][0]
