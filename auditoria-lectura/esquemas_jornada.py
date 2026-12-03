"""Cruce en memoria entre la agenda guardada y la carpeta ESQUEMAS. No escribe."""

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "backend"))

from app.clinical.caratula import _codigo_catalogo, _marcas_explicitas, numero_visita
from app.clinical.catalogo_sync import _codigo, _secciones_docx
from app.drive.client import _servicio

CARPETA = "1GK9gFYLq6zkOtH5GmqlgezJfmafsgzZe"
AGENDA = RAIZ / "backend" / "secrets" / "audit" / "agenda" / "2026-12-03.json"
MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def listar_carpeta():
    servicio = _servicio()
    hallados = []
    pagina = None
    consulta = f"'{CARPETA}' in parents and trashed = false"
    while True:
        respuesta = servicio.files().list(
            q=consulta,
            fields="nextPageToken,files(id,name,mimeType,modifiedTime)",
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
    return servicio, hallados


def catalogo(servicio, archivos):
    documentos = []
    for archivo in archivos:
        if archivo.get("mimeType") != MIME:
            continue
        try:
            secciones = _secciones_docx(servicio, archivo["id"], archivo.get("name") or "", archivo.get("modifiedTime") or "")
        except Exception:
            documentos.append({"codigo": _codigo(archivo.get("name") or ""), "legible": False, "secciones": [], "modificado": archivo.get("modifiedTime") or ""})
            continue
        documentos.append({
            "codigo": _codigo(archivo.get("name") or ""),
            "legible": True,
            "modificado": archivo.get("modifiedTime") or "",
            "secciones": [{
                "alias": item.get("alias") or "",
                "desde": item.get("desde"),
                "hasta": item.get("hasta"),
                "cantidad": len(item.get("procedimientos") or []),
                "nombres": [proc.get("nombre") or "" for proc in item.get("procedimientos") or []],
                "firma": hashlib.sha256("\n".join(proc.get("nombre") or "" for proc in item.get("procedimientos") or []).casefold().encode()).hexdigest(),
            } for item in secciones],
        })
    return documentos


def _tokens(texto):
    return [token for token in re.findall(r"\d{3,}", texto or "") if token]


def documentos_de(catalogo_leido, protocolo):
    codigo = _codigo_catalogo(protocolo)
    exactos = [doc for doc in catalogo_leido if doc["codigo"].casefold() == codigo.casefold()]
    if exactos:
        return exactos, ""
    ramas = sorted({doc["codigo"] for doc in catalogo_leido if doc["codigo"].casefold().startswith(codigo.casefold()) and doc["codigo"].casefold() != codigo.casefold()})
    if len(ramas) > 1:
        return [doc for doc in catalogo_leido if doc["codigo"] in ramas], "varias"
    if len(ramas) == 1:
        return [doc for doc in catalogo_leido if doc["codigo"] == ramas[0]], "rama"
    por_numero = []
    for token in _tokens(codigo):
        coinciden = sorted({doc["codigo"] for doc in catalogo_leido if token in doc["codigo"]})
        if len(coinciden) == 1:
            por_numero.append(coinciden[0])
    por_numero = sorted(set(por_numero))
    if len(por_numero) == 1:
        return [doc for doc in catalogo_leido if doc["codigo"] == por_numero[0]], "rama"
    if len(por_numero) > 1:
        return [], "La etiqueta coincide con más de una rama. Falta el código completo."
    familia = _familia(codigo)
    if familia:
        de_familia = sorted({doc["codigo"] for doc in catalogo_leido if doc["codigo"].casefold().startswith(familia)})
        if len(de_familia) > 1:
            return [doc for doc in catalogo_leido if doc["codigo"] in de_familia], "varias"
        if len(de_familia) == 1:
            return [doc for doc in catalogo_leido if doc["codigo"] == de_familia[0]], "rama"
    return [], "No hay esquema de este protocolo en la carpeta."


def _familia(codigo):
    texto = re.sub(r"\s+", " ", codigo.casefold())
    if "maritime" not in texto or "hf" in texto or re.search(r"\bcv\b", texto):
        return ""
    if re.search(r"maritime\s*-?\s*1\b", texto):
        return "maritime 1"
    if re.search(r"maritime\s*-?\s*2\b", texto):
        return "maritime 2"
    return ""


def secciones_de(docs, visita):
    numero = numero_visita(visita)
    secciones = [seccion for doc in docs if doc["legible"] for seccion in doc["secciones"]]
    if numero:
        orden = int(numero[1:])
        return [seccion for seccion in secciones if seccion["alias"].upper() == numero or (seccion["desde"] is not None and seccion["hasta"] is not None and seccion["desde"] <= orden <= seccion["hasta"])]
    marcas = _marcas_explicitas(visita)
    if not marcas:
        return [seccion for seccion in secciones if seccion["alias"].casefold() == visita.strip().casefold()]
    halladas = []
    for tipo, valor in marcas:
        alias = f"{tipo.upper()} {valor}" if tipo != "dia" else f"DIA {valor}"
        halladas.extend(seccion for seccion in secciones if seccion["alias"].upper().replace("Í", "I") == alias or seccion["alias"].upper() == f"MES {valor}" and tipo == "mes")
    return halladas


def _nombres(secciones):
    return next(seccion["nombres"] for seccion in secciones if seccion["cantidad"])


def resolver(docs, aviso, visita):
    if not docs:
        return "pendiente", "Falta el vínculo con el protocolo.", 0, []
    if any(not doc["legible"] for doc in docs):
        return "pendiente", "Falta el vínculo con el protocolo.", 0, []
    unicos = []
    for doc in docs:
        secciones = secciones_de([doc], visita)
        firmas = {seccion["firma"] for seccion in secciones if seccion["cantidad"]}
        if len(firmas) > 1:
            return "pendiente", "Hay varias ramas posibles.", 0, []
        if len(firmas) == 1:
            unicos.append(_nombres(secciones))
    if len(unicos) == 1:
        return "lista", "Sección única.", len(unicos[0]), unicos[0]
    if len(unicos) > 1:
        return "pendiente", "Hay varias ramas posibles.", 0, []
    if aviso == "varias":
        return "pendiente", "Hay varias ramas posibles.", 0, []
    return "pendiente", "Falta la sección de la visita.", 0, []


def main():
    servicio, archivos = listar_carpeta()
    leido = catalogo(servicio, archivos)
    agenda = json.loads(AGENDA.read_text(encoding="utf-8"))
    visitas = agenda.get("visits") or []
    print(f"Carpeta: {len(archivos)} archivos, {sum(doc['legible'] for doc in leido)} esquemas legibles")
    print(f"Citas: {len(visitas)}")
    estados = Counter()
    pendientes = Counter()
    protocolos = Counter()
    for visita in visitas:
        docs, aviso = documentos_de(leido, visita.get("protocol") or "")
        estado, motivo, _cantidad, _nombres = resolver(docs, aviso, visita.get("visit") or "")
        estados[estado] += 1
        protocolos[visita.get("protocol") or "sin protocolo"] += 1
        if estado != "lista":
            pendientes[f"{visita.get('protocol') or 'sin protocolo'} · {visita.get('visit') or 'sin visita'} · {motivo}"] += 1
    print(f"Listas: {estados['lista']} de {len(visitas)}")
    print(f"Pendientes: {estados['pendiente']}")
    print(f"Protocolos en el lote: {len(protocolos)}")
    print("Listas por protocolo y visita:")
    for visita in visitas:
        docs, aviso = documentos_de(leido, visita.get("protocol") or "")
        estado, _motivo, cantidad, _nombres = resolver(docs, aviso, visita.get("visit") or "")
        if estado == "lista":
            print(f"{visita.get('protocol')} · {visita.get('visit')} · {cantidad}")
    print("Pendientes por protocolo y visita:")
    for texto, cantidad in sorted(pendientes.items()):
        print(f"{cantidad}\t{texto}")
    claves = []
    for visita in visitas:
        clave = hashlib.sha256(str(visita.get("physician") or "").strip().casefold().encode()).hexdigest() if str(visita.get("physician") or "").strip() else ""
        if clave and clave not in claves:
            claves.append(clave)
    etiqueta = {clave: f"Médico {indice}" for indice, clave in enumerate(sorted(claves), start=1)}
    filas = []
    for indice, visita in enumerate(visitas, start=1):
        docs, aviso = documentos_de(leido, visita.get("protocol") or "")
        estado, motivo, _cantidad, nombres = resolver(docs, aviso, visita.get("visit") or "")
        modalidad = str(visita.get("modality") or "")
        if re.search(r"telef", modalidad, re.I):
            visible, es_telefonica = "Telefónica", True
        elif re.search(r"presencial", modalidad, re.I):
            visible, es_telefonica = "Presencial", False
        else:
            visible, es_telefonica = "Sin definir", False
        clave = hashlib.sha256(str(visita.get("physician") or "").strip().casefold().encode()).hexdigest() if str(visita.get("physician") or "").strip() else ""
        filas.append({
            "participanteId": f"C-{indice:02d}",
            "protocolo": visita.get("protocol") or "",
            "visita": visita.get("visit") or "",
            "medico": etiqueta.get(clave, "Médico sin definir"),
            "modalidad": visible,
            "telefonica": es_telefonica,
            "telefono": "No informado",
            "remis": "No informado",
            "hora": "",
            "procedimientos": nombres if estado == "lista" else [],
            "horarios": [],
            "estadoGuia": "Guía vinculada" if estado == "lista" else motivo,
            "alertas": [] if estado == "lista" else [motivo],
        })
    destino = RAIZ / "platform" / "prueba" / "salida" / "jornada-0312.json"
    destino.write_text(json.dumps({"fecha": "2026-12-03", "filas": filas}, ensure_ascii=False), encoding="utf-8")
    print(f"Lote de carátulas: {sum(bool(fila['procedimientos']) for fila in filas)}")


if __name__ == "__main__":
    main()
