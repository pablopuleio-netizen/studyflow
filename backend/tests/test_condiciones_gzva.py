import json
from pathlib import Path

from app.clinical.alpha_paquete import preparar_paquete
from app.clinical.ejecucion_motor import campos_visibles, validar_cierre

EVIDENCIA = Path(__file__).resolve().parents[2] / "evidencia" / "alpha" / "j2a-mc-gzva-v1.json"


def _definicion():
    paquete = preparar_paquete(json.loads(EVIDENCIA.read_text(encoding="utf-8")))
    formularios = []
    for matriz in paquete["matrices"]:
        for version in matriz["versiones"]:
            if version.get("formularios"):
                formularios = version["formularios"]
    claves = set()

    def marcar(campos):
        for campo in campos:
            if campo.get("clave_estable"):
                claves.add(campo["clave_estable"])
            marcar(campo.get("campos") or [])

    for formulario in formularios:
        marcar(formulario["campos"])
    salida = []
    rotas = []
    for formulario in formularios:
        condiciones = []

        def recorrer(campos):
            for campo in campos:
                destinos = []
                for destino in campo.get("oculta_si_no") or []:
                    if destino in claves:
                        destinos.append(destino)
                    else:
                        rotas.append(destino)
                if campo.get("clave_estable"):
                    condiciones.append({"origen": campo["clave_estable"], "destinos": destinos})
                recorrer(campo.get("campos") or [])

        recorrer(formulario["campos"])
        salida.append({
            "campos": [_nodo(campo) for campo in formulario["campos"]],
            "condiciones": condiciones,
        })
    return {"formularios": salida}, rotas


def _nodo(campo):
    return {
        "clave": campo.get("clave_estable") or "",
        "tipo": campo["tipo"],
        "obligatorio": campo.get("obligatorio"),
        "campos": [_nodo(hijo) for hijo in campo.get("campos") or []],
    }


def test_las_condiciones_ocultan_sin_inventar_los_siete_destinos():
    definicion, rotas = _definicion()
    assert len(rotas) == 7
    pares = [(condicion["origen"], destino) for formulario in definicion["formularios"] for condicion in formulario["condiciones"] for destino in condicion["destinos"]]
    assert len(pares) == 39
    for origen, destino in pares:
        visibles = campos_visibles(definicion, {origen: False})
        assert destino not in visibles
        faltan = validar_cierre(definicion, {origen: False, destino: None})
        assert destino not in faltan
        assert destino in campos_visibles(definicion, {origen: True})
