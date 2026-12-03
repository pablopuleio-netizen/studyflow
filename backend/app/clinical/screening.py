"""Cruce de solo lectura con la planilla Screening y FCI. No guarda nombres."""

import json
import re
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.drive.client import TOKEN

CACHE = Path(__file__).resolve().parents[2] / "secrets" / "audit" / "screening" / "ultima.json"
NOMBRE = "Screening y FCI versiones - FINAL"
AVISO = "No se pudo leer Screening y FCI. Se conserva la última copia válida."


def _plano(texto: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (texto or "").casefold()).split())


def _es_identificador(encabezado: str) -> bool:
    texto = _plano(encabezado)
    if not texto or "nombre" in texto or "apellido" in texto or "telefono" in texto or "direccion" in texto:
        return False
    return texto in {"id", "n", "nro"} or "paciente" in texto or texto.startswith("nro") or texto.startswith("numero")


def _es_telefono(encabezado: str) -> bool:
    texto = _plano(encabezado)
    return "telefono" in texto or "celular" in texto or "whatsapp" in texto or texto == "tel" or texto.startswith("tel ")


def _es_fci(encabezado: str) -> bool:
    texto = _plano(encabezado)
    return "fci" in texto or "consint" in texto or texto.startswith("ci ") or " firmo" in f" {texto}" or texto.startswith("firmo")


def _indice(fila: list, indice: int) -> str:
    if indice >= len(fila):
        return ""
    return str(fila[indice] or "").strip().replace("\n", " ")[:80]


def leer() -> dict:
    """Lee la planilla más reciente. Si falla, devuelve la última copia válida."""
    try:
        copia = _leer_drive()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(copia, ensure_ascii=False), encoding="utf-8")
        return copia
    except Exception:
        if CACHE.is_file():
            guardada = json.loads(CACHE.read_text(encoding="utf-8"))
            guardada["aviso"] = AVISO
            return guardada
        return {"aviso": AVISO, "filas": [], "hojas": []}


def _leer_drive() -> dict:
    archivos = []
    credenciales = Credentials.from_authorized_user_file(str(TOKEN))
    drive = build("drive", "v3", credentials=credenciales, cache_discovery=False)
    consulta = "name = '%s' and trashed = false" % NOMBRE.replace("'", "\\'")
    hallados = drive.files().list(
        q=consulta, fields="files(id,modifiedTime)", pageSize=10,
        corpora="allDrives", includeItemsFromAllDrives=True, supportsAllDrives=True,
    ).execute().get("files") or []
    if not hallados:
        raise RuntimeError("sin planilla")
    elegido = sorted(hallados, key=lambda item: item.get("modifiedTime") or "", reverse=True)[0]
    sheets = build("sheets", "v4", credentials=credenciales, cache_discovery=False)
    meta = sheets.spreadsheets().get(spreadsheetId=elegido["id"], fields="sheets.properties.title").execute()
    filas = []
    hojas = []
    titulos = [hoja["properties"]["title"] for hoja in meta.get("sheets") or []]
    rangos = ["'" + titulo.replace("'", "''") + "'!A1:AZ400" for titulo in titulos]
    bloques = sheets.spreadsheets().values().batchGet(spreadsheetId=elegido["id"], ranges=rangos).execute().get("valueRanges") or []
    for titulo, bloque in zip(titulos, bloques):
        hojas.append(titulo)
        valores = bloque.get("values") or []
        if not valores:
            continue
        encabezados = [str(celda) for celda in valores[0]]
        ids = [indice for indice, celda in enumerate(encabezados) if _es_identificador(celda)]
        fci = [indice for indice, celda in enumerate(encabezados) if _es_fci(celda)]
        if not ids:
            continue
        for fila in valores[1:]:
            identificador = next((_indice(fila, indice) for indice in ids if _indice(fila, indice)), "")
            if not identificador or not re.search(r"\d", identificador):
                continue
            datos = [f"{encabezados[indice][:40]}: {_indice(fila, indice)}" for indice in fci if _indice(fila, indice)]
            nacimiento = next((_indice(fila, indice) for indice, celda in enumerate(encabezados) if "nac" in _plano(celda) and _indice(fila, indice)), "")
            telefonos = [indice for indice, celda in enumerate(encabezados) if _es_telefono(celda)]
            telefono = next((_indice(fila, indice) for indice in telefonos if _indice(fila, indice)), "")
            filas.append({"hoja": titulo, "participante": identificador, "fci": datos[:6], "nacimiento": nacimiento, "telefono": telefono})
    return {"aviso": "", "modificado": elegido.get("modifiedTime"), "hojas": hojas, "filas": filas, "archivos": []}


def cruzar(protocolo: str, participante: str, copia: dict) -> dict:
    codigo = _plano(protocolo)
    buscado = (participante or "").strip()
    if not buscado or buscado.upper().startswith("ID "):
        return {"estado": "sin coincidencia", "detalle": "La cita no tiene identificador para cruzar con Screening.", "nacimiento": "", "telefono": ""}
    piezas = [pieza for pieza in codigo.split() if len(pieza) >= 4]
    hojas = []
    for nombre in {fila["hoja"] for fila in copia.get("filas") or []}:
        plano = _plano(nombre)
        if (codigo and codigo in plano) or any(pieza in plano for pieza in piezas):
            hojas.append(nombre)
    if len(hojas) > 1:
        return {"estado": "ambigua", "detalle": "Varias hojas de Screening coinciden con el protocolo.", "nacimiento": "", "telefono": ""}
    if not hojas:
        return {"estado": "sin coincidencia", "detalle": "No hay una hoja de Screening para este protocolo.", "nacimiento": "", "telefono": ""}
    filas = [fila for fila in copia.get("filas") or [] if fila["hoja"] == hojas[0] and fila["participante"].casefold() == buscado.casefold()]
    if len(filas) > 1:
        return {"estado": "ambigua", "detalle": "El identificador aparece más de una vez en la hoja de Screening.", "nacimiento": "", "telefono": ""}
    if not filas:
        return {"estado": "sin coincidencia", "detalle": "El identificador no está en la hoja de Screening de este protocolo.", "nacimiento": "", "telefono": ""}
    detalle = " · ".join(filas[0]["fci"]) or "Vinculado en Screening. La fila no tiene columnas de FCI con dato."
    return {"estado": "vinculada", "detalle": detalle, "nacimiento": filas[0].get("nacimiento") or "", "telefono": filas[0].get("telefono") or ""}
