"""Actualiza el catálogo operativo al sincronizar Agenda. Solo lee Drive."""

import io
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.clinical.models import GuiaDrive
from app.drive.client import _servicio

MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
LECTOR = "2"
CARPETA_ESQUEMAS = json.loads((Path(__file__).resolve().parents[2] / "config" / "vinculos_esquema.json").read_text(encoding="utf-8"))["carpeta"]


def refrescar_catalogo_operativo(session: Session, centro_id: int) -> dict:
    """Relee un archivo modificado y actualiza secciones y fecha juntas. No escribe en Drive."""
    servicio = _servicio()
    conocidos = session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id)).all()
    por_archivo: dict[str, list[GuiaDrive]] = {}
    for guia in conocidos:
        por_archivo.setdefault(guia.archivo_id, []).append(guia)
    vistos = set(por_archivo)
    consulta = "'%s' in parents and mimeType = '%s' and trashed = false" % (CARPETA_ESQUEMAS, MIME_DOCX)
    hallados = []
    pagina = None
    while True:
        respuesta = servicio.files().list(
            q=consulta,
            fields="nextPageToken,files(id,name,modifiedTime)",
            pageSize=100,
            pageToken=pagina,
            corpora="allDrives",
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
        ).execute()
        hallados.extend(respuesta.get("files") or [])
        pagina = respuesta.get("nextPageToken")
        if not pagina:
            break
    nuevos = 0
    modificados = 0
    sin_cambios = 0
    avisos: list[str] = []
    for archivo in hallados:
        archivo_id = archivo["id"]
        modificado = archivo.get("modifiedTime") or ""
        actuales = por_archivo.get(archivo_id) or []
        if actuales and all(item.modificado == modificado and (item.version_declarada or "") == LECTOR for item in actuales):
            sin_cambios += 1
            vistos.discard(archivo_id)
            continue
        try:
            secciones = _secciones_docx(servicio, archivo_id, archivo["name"], modificado)
        except Exception:
            avisos.append(f"No se pudo leer «{archivo.get('name') or archivo_id}». Se conserva la última copia válida.")
            vistos.discard(archivo_id)
            continue
        if not secciones:
            if actuales:
                avisos.append(f"No se pudo leer «{archivo.get('name') or archivo_id}». Se conserva la última copia válida.")
            vistos.discard(archivo_id)
            continue
        if actuales:
            _aplicar_secciones(session, centro_id, archivo_id, archivo["name"], modificado, secciones, actuales)
            modificados += 1
        else:
            _aplicar_secciones(session, centro_id, archivo_id, archivo["name"], modificado, secciones, [])
            nuevos += 1
        vistos.discard(archivo_id)
    session.flush()
    return {"sin_cambios": sin_cambios, "nuevos": nuevos, "modificados": modificados, "conservados": len(vistos), "avisos": avisos}


def _aplicar_secciones(session: Session, centro_id: int, archivo_id: str, nombre: str, modificado: str, secciones: list[dict], actuales: list[GuiaDrive]) -> None:
    """Actualiza el texto y la fecha después de una lectura correcta. Una sección ausente deja de aplicarse."""
    por_seccion = {item.seccion: item for item in actuales}
    presentes = set()
    unicas = []
    for seccion in secciones:
        if seccion["seccion"][:120] in {item["seccion"][:120] for item in unicas}:
            continue
        unicas.append(seccion)
    for seccion in unicas:
        titulo = seccion["seccion"][:120]
        presentes.add(titulo)
        guia = por_seccion.get(titulo)
        if guia is None:
            session.add(GuiaDrive(
                centro_id=centro_id,
                archivo_id=archivo_id,
                codigo_protocolo=seccion["codigo"],
                nombre=nombre[:300],
                enlace=f"https://drive.google.com/file/d/{archivo_id}/view",
                seccion=titulo,
                alias_visita=seccion["alias"][:80],
                visita_desde=seccion["desde"],
                visita_hasta=seccion["hasta"],
                modificado=modificado[:40],
                version_declarada=LECTOR,
                estado="borrador",
                operativa=True,
                procedimientos=seccion["procedimientos"],
                creado_en=datetime.now(timezone.utc),
            ))
            continue
        guia.procedimientos = seccion["procedimientos"]
        guia.modificado = modificado[:40]
        guia.nombre = nombre[:300]
        guia.codigo_protocolo = seccion["codigo"]
        guia.alias_visita = seccion["alias"][:80]
        guia.visita_desde = seccion["desde"]
        guia.visita_hasta = seccion["hasta"]
        guia.version_declarada = LECTOR
        guia.operativa = True
    for guia in actuales:
        if guia.seccion not in presentes:
            guia.operativa = False


def _secciones_docx(servicio, archivo_id: str, nombre: str, modificado: str) -> list[dict]:
    blob = servicio.files().get_media(fileId=archivo_id).execute()
    lineas = _lineas(blob)
    codigo = _codigo(nombre)
    secciones = []
    actual = None
    rama = ""
    for linea in lineas:
        contexto = _contexto_rama(linea)
        if contexto is not None:
            if actual and actual["lineas"]:
                secciones.append(actual)
            actual = None
            rama = contexto
            continue
        encabezado = _encabezado(linea)
        if encabezado:
            if actual and actual["lineas"]:
                secciones.append(actual)
            titulo = f"{rama} · {linea}" if rama else linea
            actual = {"codigo": codigo, "seccion": titulo[:120], "alias": encabezado["alias"], "desde": encabezado["desde"], "hasta": encabezado["hasta"], "lineas": []}
            continue
        if actual is not None:
            actual["lineas"].append(linea[:300])
    if actual and actual["lineas"]:
        secciones.append(actual)
    return [{
        **item,
        "procedimientos": [{"orden": indice, "nombre": texto, "condicion": "en fértiles" if "fértiles" in texto.casefold() or "fertiles" in texto.casefold() else ""} for indice, texto in enumerate(item["lineas"], start=1)],
    } for item in secciones]


def _lineas(blob: bytes) -> list[str]:
    with zipfile.ZipFile(io.BytesIO(blob)) as paquete:
        raiz = ElementTree.fromstring(paquete.read("word/document.xml"))
    lineas = []
    for parrafo in raiz.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        texto = "".join(nodo.text or "" for nodo in parrafo.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t")).strip()
        if texto:
            lineas.append(texto)
    return lineas


def _codigo(nombre: str) -> str:
    texto = re.sub(r"(?i)^protocolo\s+", "", nombre)
    texto = re.sub(r"(?i)\s+esquema de visitas.*$", "", texto)
    return texto.replace(".docx", "").strip()[:80] or nombre[:80]


def _contexto_rama(linea: str) -> str | None:
    """Un título de rama cambia el contexto. None deja la línea para la sección actual."""
    bajo = linea.strip().casefold().replace("í", "i")
    if re.match(r"^ramas?\s+ciegas?\b", bajo):
        return "Ramas ciegas"
    if re.match(r"^rama\s+abierta\b", bajo):
        return "Rama abierta"
    if bajo.startswith("extension del estudio"):
        return ""
    return None


def _encabezado(linea: str) -> dict | None:
    texto = linea.strip()
    bajo = texto.casefold()
    if bajo.startswith("visitas") or bajo.startswith("visita de pre"):
        return None
    if not (re.match(r"^(visita|semana|v\s*\d+|d[ií]a\b|mes\b|telef)", bajo) or re.search(r"=\s*v\s*\d+", bajo)):
        return None
    rango = re.search(r"visita\s*(\d+)\s*a\s*visita\s*(\d+)", bajo)
    if rango:
        return {"alias": f"V{int(rango.group(1))}", "desde": int(rango.group(1)), "hasta": int(rango.group(2))}
    visita = re.search(r"\bv\s*(\d+)\b", bajo) or re.search(r"\bvisita\s*(\d+)\b", bajo)
    if visita and int(visita.group(1)) < 100:
        numero = int(visita.group(1))
        return {"alias": f"V{numero}", "desde": numero, "hasta": numero}
    mes = re.search(r"\bmes\s*(\d+)\b", bajo)
    if mes:
        return {"alias": f"MES {int(mes.group(1))}", "desde": None, "hasta": None}
    return {"alias": texto[:80], "desde": None, "hasta": None}
