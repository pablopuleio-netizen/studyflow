"""La aclaración ANMAT/cortisol no es procedimiento de V11; queda como nota de protocolo."""

from app.clinical.catalogo_sync import (
    _es_inicio_aclaracion_cortisol,
    _secciones_de_lineas,
    notas_protocolo,
)


INICIO = (
    "Tras una revisión interna del protocolo y de la carta de ANMAT en relación con "
    "la determinación de cortisol sérico local, originada por consultas recibidas de "
    "algunos de los centros, creemos importante aclararles lo siguiente:"
)
LINEA_V1 = (
    "-La Toma de cortisol a nivel local en visita de Screening (Visita 1) no está "
    "contemplado dentro de las acciones previstas en esa etapa de trabajo. Al parecer, "
    "hubo una confusión en la interpretación de las indicaciones compartidas previamente, "
    "lo que derivó en la ejecución de dicho procedimiento."
)
LINEA_V34 = (
    "-Según el protocolo vigente, el análisis de cortisol a nivel local está previsto "
    "únicamente para la VISITAS 3 y 4."
)
LINEA_CENTRAL = (
    "-Como parte de las pruebas analíticas de seguridad del laboratorio central, se "
    "incluye la prueba de Cortisol durante todas las visitas a la clínica, incluida "
    "la visita de Selección."
)


def test_inicio_aclaracion_cortisol_es_explicito():
    assert _es_inicio_aclaracion_cortisol(INICIO)
    assert _es_inicio_aclaracion_cortisol("Tras una revision interna del protocolo")
    assert not _es_inicio_aclaracion_cortisol("-Según el protocolo vigente, el análisis")
    assert not _es_inicio_aclaracion_cortisol("PRUEBA DE CORTISOL (antes de las 9hs)")
    assert not _es_inicio_aclaracion_cortisol("CONSULTA")


def test_aclaracion_cortisol_sale_de_v11_como_nota():
    lineas = [
        "VISITA 9:",
        "TELEFONICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
        "VISITA 10",
        "EA/EAS/EAEI/EP",
        "CONSULTA",
        "VISITA 11: TELEFONICA",
        "CONSULTA",
        "EA/EAS/EAEI/EP",
        INICIO,
        LINEA_V1,
        LINEA_V34,
        LINEA_CENTRAL,
    ]
    secciones = _secciones_de_lineas("Protocolo EASI 0020 esquema de visitas.docx", lineas)
    por = {item["alias"]: item for item in secciones if not item.get("es_nota_protocolo")}
    notas = notas_protocolo(secciones)

    assert por["V11"]["lineas"] == ["CONSULTA", "EA/EAS/EAEI/EP"]
    assert len(por["V11"]["procedimientos"]) == 2
    assert len(notas) == 1
    assert notas[0]["notas"] == [INICIO, LINEA_V1, LINEA_V34, LINEA_CENTRAL]
    assert [item["tipo"] for item in notas[0]["procedimientos"]] == ["alcance", "nota", "nota", "nota", "nota"]
    assert [item["nombre"] for item in notas[0]["procedimientos"] if item["tipo"] == "nota"] == [
        INICIO,
        LINEA_V1,
        LINEA_V34,
        LINEA_CENTRAL,
    ]
    assert "V1" in notas[0]["alcance"] and "V3" in notas[0]["alcance"]
    assert "central" in notas[0]["alcance"].casefold()
    # Un guion suelto en otra visita no se interpreta como nota.
    assert "-Según" not in "\n".join(por["V10"]["lineas"])


def test_guion_de_procedimiento_no_abre_nota():
    secciones = _secciones_de_lineas(
        "Protocolo EASI 0020 esquema de visitas.docx",
        [
            "VISITA 6:",
            "EA/EAS/EAEI/EP",
            "PRUEBA DE CORTISOL (antes de las 9hs)",
            "- comentario operativo de la visita",
            "COMPLIACE",
        ],
    )
    assert notas_protocolo(secciones) == []
    assert secciones[0]["lineas"][-2] == "- comentario operativo de la visita"
