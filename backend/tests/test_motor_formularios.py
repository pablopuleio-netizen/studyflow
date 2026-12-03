import json
from pathlib import Path

from app.clinical.alpha_paquete import CATALOGO_POR_SYNC, preparar_paquete
from app.clinical.catalog import TIPOS_DE_CAMPO

EVIDENCIA = Path(__file__).resolve().parents[2] / "evidencia" / "alpha" / "j2a-mc-gzva-v1.json"


def test_los_quince_formularios_usan_tipos_conocidos_y_catalogos_reales():
    paquete = preparar_paquete(json.loads(EVIDENCIA.read_text(encoding="utf-8")))
    formularios = []
    for matriz in paquete["matrices"]:
        for version in matriz["versiones"]:
            if version.get("formularios"):
                formularios = version["formularios"]
    assert len(formularios) == 15
    tipos = set()
    catalogos = set()
    claves = set()
    condiciones = []

    def recorrer(campos):
        for campo in campos:
            assert campo["tipo"] in TIPOS_DE_CAMPO
            tipos.add(campo["tipo"])
            if campo.get("clave_estable"):
                claves.add(campo["clave_estable"])
            if campo.get("catalogo"):
                catalogos.add(campo["catalogo"])
            for destino in campo.get("oculta_si_no") or []:
                condiciones.append(destino)
            recorrer(campo.get("campos") or [])

    for formulario in formularios:
        recorrer(formulario["campos"])
    rotas = [destino for destino in condiciones if destino not in claves]
    assert catalogos == set(CATALOGO_POR_SYNC.values())
    assert len(rotas) == 7
    assert {"SnomedField", "BMIField", "ArrayField", "FileUploadField", "SelectAsyncField", "PersonalHistoryOpenItemsField"} <= tipos
