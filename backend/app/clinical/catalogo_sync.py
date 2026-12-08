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


def _es_guia_nota(guia: GuiaDrive) -> bool:
    """Fila de nota de protocolo: consultable, nunca visita de procedimientos."""
    if (guia.alias_visita or "").strip().casefold() == "nota":
        return True
    return (guia.seccion or "").startswith("NOTA PROTOCOLO")


def _procedimientos_nota(notas: list[str], alcance: str) -> list[dict]:
    filas = [{"orden": 0, "nombre": alcance, "condicion": "", "tipo": "alcance"}]
    for indice, texto in enumerate(notas, start=1):
        filas.append({"orden": indice, "nombre": texto, "condicion": "", "tipo": "nota"})
    return filas


def _codigo_coincide_nota(pedido: str, guardado: str) -> bool:
    a = (pedido or "").strip().casefold()
    b = (guardado or "").strip().casefold()
    if not a:
        return True
    if a == b or a in b or b in a:
        return True
    return "easi" in a and "easi" in b and "0020" in a and "0020" in b


def leer_notas_protocolo(session: Session, centro_id: int, *, codigo: str = "", archivo_id: str = "") -> list[dict]:
    """Notas guardadas del esquema. No son procedimientos de visita."""
    guias = session.scalars(select(GuiaDrive).where(GuiaDrive.centro_id == centro_id, GuiaDrive.operativa.is_(True))).all()
    salida = []
    for guia in guias:
        if not _es_guia_nota(guia):
            continue
        if archivo_id and guia.archivo_id != archivo_id:
            continue
        if not _codigo_coincide_nota(codigo, guia.codigo_protocolo):
            continue
        procs = [item for item in (guia.procedimientos or []) if isinstance(item, dict)]
        alcance = next((str(item.get("nombre") or "") for item in procs if item.get("tipo") == "alcance"), "")
        lineas = [str(item.get("nombre") or "") for item in procs if item.get("tipo") == "nota" and item.get("nombre")]
        salida.append({
            "id": guia.id,
            "archivo_id": guia.archivo_id,
            "codigo_protocolo": guia.codigo_protocolo,
            "seccion": guia.seccion,
            "alcance": alcance,
            "lineas": lineas,
            "modificado": guia.modificado,
            "enlace": guia.enlace,
        })
    return salida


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
        if seccion.get("es_nota_protocolo"):
            procedimientos = _procedimientos_nota(seccion.get("notas") or [], seccion.get("alcance") or "")
        else:
            procedimientos = seccion["procedimientos"]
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
                procedimientos=procedimientos,
                creado_en=datetime.now(timezone.utc),
            ))
            continue
        guia.procedimientos = procedimientos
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
    return _secciones_de_lineas(nombre, _lineas(blob))


def _es_inicio_aclaracion_cortisol(linea: str) -> bool:
    """Bloque fijo del esquema EASI: aclaración ANMAT/cortisol. No es un procedimiento de visita."""
    return bool(re.match(r"^Tras una revisi[oó]n interna\b", (linea or "").strip(), re.IGNORECASE))


def _cerrar_nota_protocolo(codigo: str, notas: list[str]) -> dict:
    alcance = (
        "Cortisol local: no en Screening/V1; solo V3 y V4. "
        "Cortisol de laboratorio central: visitas clínicas, incluida Selección."
    )
    return {
        "codigo": codigo,
        "seccion": "NOTA PROTOCOLO · aclaración cortisol",
        "alias": "NOTA",
        "desde": None,
        "hasta": None,
        "lineas": [],
        "notas": list(notas),
        "es_nota_protocolo": True,
        "procedimientos": _procedimientos_nota(notas, alcance),
        "alcance": alcance,
    }


def notas_protocolo(secciones: list[dict]) -> list[dict]:
    """Notas del documento aparte de las visitas. Sin checkbox ni horario de procedimiento."""
    return [item for item in secciones if item.get("es_nota_protocolo")]


def _secciones_de_lineas(nombre: str, lineas: list[str]) -> list[dict]:
    """Parte el esquema en secciones. Una TELEFONICA suelta no abre sección nueva."""
    codigo = _codigo(nombre)
    secciones = []
    actual = None
    rama = ""
    notas_actual: list[str] | None = None
    for linea in lineas:
        if _es_inicio_aclaracion_cortisol(linea):
            if actual and actual["lineas"]:
                secciones.append(actual)
            actual = None
            if notas_actual:
                secciones.append(_cerrar_nota_protocolo(codigo, notas_actual))
            notas_actual = [linea.strip()]
            continue
        if notas_actual is not None:
            encabezado_en_nota = _encabezado(linea)
            if encabezado_en_nota and not _es_inicio_aclaracion_cortisol(linea):
                secciones.append(_cerrar_nota_protocolo(codigo, notas_actual))
                notas_actual = None
            else:
                notas_actual.append(linea.strip())
                continue
        contexto = _contexto_rama(linea)
        if contexto is not None:
            if actual and actual["lineas"]:
                secciones.append(actual)
            actual = None
            rama = contexto
            continue
        if actual is not None and actual.get("desde") is not None and _es_solo_modalidad_telefonica(linea):
            if "telef" not in actual["seccion"].casefold().replace("í", "i"):
                actual["seccion"] = f"{actual['seccion'].rstrip()} TELEFONICA"[:120]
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
    if notas_actual:
        secciones.append(_cerrar_nota_protocolo(codigo, notas_actual))
    return [{
        **item,
        "procedimientos": item.get("procedimientos")
        if item.get("es_nota_protocolo")
        else [
            {
                "orden": indice,
                "nombre": texto,
                "condicion": "en fértiles" if "fértiles" in texto.casefold() or "fertiles" in texto.casefold() else "",
            }
            for indice, texto in enumerate(item["lineas"], start=1)
        ],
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


def _es_solo_modalidad_telefonica(linea: str) -> bool:
    """TELEFONICA / TELEFÓNICA suelta: modalidad, no encabezado de sección."""
    bajo = (
        linea.strip()
        .casefold()
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
    )
    return bool(re.fullmatch(r"telefonica?s?", bajo))


def _encabezado(linea: str) -> dict | None:
    texto = linea.strip()
    bajo = texto.casefold()
    if bajo.startswith("visitas") or bajo.startswith("visita de pre"):
        return None
    # La modalidad suelta no abre sección; sí lo hacen encabezados con visita o rango.
    if _es_solo_modalidad_telefonica(texto):
        return None
    if not (re.match(r"^(visita|semana|week|w\s*\d+|v\s*\d+|d[ií]a\b|day\b|d\s*\d+|mes\b|telef)", bajo) or re.search(r"=\s*v\s*\d+", bajo)):
        return None
    rango = re.search(r"visita\s*(\d+)\s*a\s*visita\s*(\d+)", bajo)
    if rango:
        return {"alias": f"V{int(rango.group(1))}", "desde": int(rango.group(1)), "hasta": int(rango.group(2))}
    # V≡visita, W≡week/semana, D≡day/día.
    visita = re.search(r"\b(?:visita|v)\s*(\d+)[a-z]?\b", bajo)
    if visita and int(visita.group(1)) < 100:
        numero = int(visita.group(1))
        return {"alias": f"V{numero}", "desde": numero, "hasta": numero}
    semana = re.search(r"\b(?:semana|week|w)\s*(\d+)\b", bajo)
    if semana:
        return {"alias": f"SEMANA {int(semana.group(1))}", "desde": None, "hasta": None}
    dia = re.search(r"\b(?:dia|day|d)\s*(\d+)\b", bajo)
    if dia:
        return {"alias": f"DIA {int(dia.group(1))}", "desde": None, "hasta": None}
    mes = re.search(r"\b(?:mes|month)\s*(\d+)\b", bajo)
    if mes:
        return {"alias": f"MES {int(mes.group(1))}", "desde": None, "hasta": None}
    return {"alias": texto[:80], "desde": None, "hasta": None}
