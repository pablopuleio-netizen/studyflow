"""Cruce de solo lectura con la planilla Screening y FCI. No guarda nombres."""

import json
import re
from pathlib import Path

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.drive.client import TOKEN

CACHE = Path(__file__).resolve().parents[2] / "secrets" / "audit" / "screening" / "ultima.json"
CONFIG = Path(__file__).resolve().parents[2] / "config" / "screening.json"
NOMBRE = "Screening y FCI versiones - FINAL"
AVISO = "No se pudo leer Screening y FCI. Se conserva la última copia válida."


def _config() -> dict:
    if not CONFIG.is_file():
        return {"planilla_id": "", "planilla_id_confirmado": False, "nombre_fallback": NOMBRE, "filas_introductorias_max": 8, "hojas": {}}
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {"planilla_id": "", "planilla_id_confirmado": False, "nombre_fallback": NOMBRE, "filas_introductorias_max": 8, "hojas": {}}


def _plano(texto: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (texto or "").casefold()).split())


def _es_identificador(encabezado: str) -> bool:
    texto = _plano(encabezado)
    if not texto or "nombre" in texto or "apellido" in texto or "telefono" in texto or "direccion" in texto:
        return False
    return texto in {"id", "n", "nro"} or "paciente" in texto or texto.startswith("nro") or texto.startswith("numero")


def _es_nombre(encabezado: str) -> bool:
    texto = _plano(encabezado)
    return "nombre" in texto or "apellido" in texto or texto in {"paciente nombre", "apellidos"}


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


def _fila_parece_encabezado(fila: list[str]) -> bool:
    textos = [str(celda or "") for celda in fila]
    if any(_es_identificador(celda) for celda in textos):
        return True
    marcadores = sum(1 for celda in textos if _es_nombre(celda) or _es_telefono(celda) or _es_fci(celda) or "nac" in _plano(celda))
    return marcadores >= 2


def _localizar_encabezado(valores: list[list], max_intro: int) -> tuple[int, list[str]]:
    tope = min(len(valores), max(1, max_intro))
    for indice in range(tope):
        fila = [str(celda) for celda in (valores[indice] or [])]
        if _fila_parece_encabezado(fila):
            return indice, fila
    return 0, [str(celda) for celda in (valores[0] or [])]


def _indices_id(encabezados: list[str], hoja: str, cfg: dict) -> list[int]:
    meta = (cfg.get("hojas") or {}).get(hoja) or {}
    for clave, valor in (cfg.get("hojas") or {}).items():
        if _plano(clave) in _plano(hoja) or _plano(hoja) in _plano(clave):
            meta = valor or meta
            break
    columna = meta.get("columna_id")
    if isinstance(columna, int) and 0 <= columna < len(encabezados):
        return [columna]
    encabezado_confirmado = (meta.get("encabezado_id_confirmado") or "").strip()
    if encabezado_confirmado:
        plano = _plano(encabezado_confirmado)
        hallados = [indice for indice, celda in enumerate(encabezados) if _plano(celda) == plano or plano in _plano(celda)]
        if hallados:
            return hallados
    return [indice for indice, celda in enumerate(encabezados) if _es_identificador(celda)]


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
    cfg = _config()
    credenciales = Credentials.from_authorized_user_file(str(TOKEN))
    drive = build("drive", "v3", credentials=credenciales, cache_discovery=False)
    elegido = None
    if cfg.get("planilla_id") and cfg.get("planilla_id_confirmado"):
        elegido = {"id": str(cfg["planilla_id"]), "modifiedTime": ""}
    else:
        nombre = str(cfg.get("nombre_fallback") or NOMBRE)
        consulta = "name = '%s' and trashed = false" % nombre.replace("'", "\\'")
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
    max_intro = int(cfg.get("filas_introductorias_max") or 8)
    for titulo, bloque in zip(titulos, bloques):
        hojas.append(titulo)
        valores = bloque.get("values") or []
        if not valores:
            continue
        inicio, encabezados = _localizar_encabezado(valores, max_intro)
        ids = _indices_id(encabezados, titulo, cfg)
        fci = [indice for indice, celda in enumerate(encabezados) if _es_fci(celda)]
        nombres = [indice for indice, celda in enumerate(encabezados) if _es_nombre(celda)]
        if not ids:
            continue
        for fila in valores[inicio + 1:]:
            identificador = next((_indice(fila, indice) for indice in ids if _indice(fila, indice)), "")
            nombre = next((_indice(fila, indice) for indice in nombres if _indice(fila, indice)), "")
            if not identificador or not re.search(r"\d", identificador):
                continue
            datos = [f"{encabezados[indice][:40]}: {_indice(fila, indice)}" for indice in fci if _indice(fila, indice)]
            nacimiento = next((_indice(fila, indice) for indice, celda in enumerate(encabezados) if "nac" in _plano(celda) and _indice(fila, indice)), "")
            telefonos = [indice for indice, celda in enumerate(encabezados) if _es_telefono(celda)]
            telefono = next((_indice(fila, indice) for indice in telefonos if _indice(fila, indice)), "")
            filas.append({
                "hoja": titulo,
                "participante": identificador,
                "nombre": nombre,
                "fci": datos[:6],
                "nacimiento": nacimiento,
                "telefono": telefono,
                "encabezado_en_fila": inicio + 1,
            })
    return {
        "aviso": "" if cfg.get("planilla_id_confirmado") else "Screening usa búsqueda por nombre hasta confirmar el ID canónico de la planilla.",
        "modificado": elegido.get("modifiedTime"),
        "hojas": hojas,
        "filas": filas,
        "archivos": [],
        "planilla_id": elegido.get("id") or "",
        "planilla_id_confirmado": bool(cfg.get("planilla_id_confirmado")),
    }


def cruzar(protocolo: str, participante: str, copia: dict) -> dict:
    codigo = _plano(protocolo)
    buscado = (participante or "").strip()
    if not buscado or buscado.upper().startswith("ID "):
        return {
            "estado": "pendiente",
            "detalle": "La cita no tiene identificador confirmado para cruzar con Screening. La guía puede cargarse si protocolo y visita son inequívocos.",
            "nacimiento": "",
            "telefono": "",
        }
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
    por_id = [fila for fila in copia.get("filas") or [] if fila["hoja"] == hojas[0] and fila["participante"].casefold() == buscado.casefold()]
    por_nombre = [
        fila for fila in copia.get("filas") or []
        if fila["hoja"] == hojas[0] and (fila.get("nombre") or "").casefold() == buscado.casefold() and fila["participante"].casefold() != buscado.casefold()
    ]
    if len(por_id) > 1:
        return {"estado": "ambigua", "detalle": f"El identificador aparece {len(por_id)} veces en la hoja de Screening (filas múltiples).", "nacimiento": "", "telefono": ""}
    if por_id and por_nombre:
        return {"estado": "ambigua", "detalle": "Hay coincidencia por ID y también por nombre en otra fila; quedan distinguibles y requieren revisión.", "nacimiento": "", "telefono": ""}
    if len(por_nombre) > 1:
        return {"estado": "ambigua", "detalle": f"El nombre aparece en {len(por_nombre)} filas distintas de Screening.", "nacimiento": "", "telefono": ""}
    if por_nombre and not por_id:
        return {
            "estado": "ambigua",
            "detalle": "Coincidencia solo por nombre (sin ID coincidente). Distinguible de un cruce por identificador.",
            "nacimiento": por_nombre[0].get("nacimiento") or "",
            "telefono": por_nombre[0].get("telefono") or "",
        }
    if not por_id:
        return {"estado": "sin coincidencia", "detalle": "El identificador no está en la hoja de Screening de este protocolo.", "nacimiento": "", "telefono": ""}
    detalle = " · ".join(por_id[0]["fci"]) or "Vinculado en Screening. La fila no tiene columnas de FCI con dato."
    return {"estado": "vinculada", "detalle": detalle, "nacimiento": por_id[0].get("nacimiento") or "", "telefono": por_id[0].get("telefono") or ""}
