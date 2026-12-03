"""Lector independiente de conciliación.

Reutiliza el OAuth y los módulos del backend operativo. No los modifica.
No copia credenciales, no escribe Calendar, Drive, Firestore ni Alpha,
y no guarda auditoría ni información clínica.
"""

import argparse
import hashlib
import re
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "backend"))

from app.calendar.google_client import GoogleCalendarClient, _parse_google_moment
from app.calendar.models import RawCalendarEvent
from app.calendar.normalizer import normalize_event, planificar_visitas
from app.calendar.registry import SOURCES, resolve_study
from app.clinical.catalogo_sync import _secciones_docx
from app.drive.client import TOKEN as TOKEN_DRIVE
from app.drive.client import _servicio as servicio_drive
from app.drive.client import estado as estado_drive

VISITA = re.compile(r"\bV\d+\b", re.IGNORECASE)
HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
CAMPOS_CITA = ("id", "protocolo", "visita", "medico", "modalidad", "participante", "participanteId", "hora")


def ocultar(calendar_id: str) -> str:
    local, separador, dominio = calendar_id.partition("@")
    if not separador or len(local) < 12:
        return "identificador oculto"
    return f"{local[:6]}…{local[-4:]}@{dominio}"


def mensaje_seguro(error: Exception) -> str:
    texto = str(error)
    texto = re.sub(r"ya29\.[A-Za-z0-9_\-]+", "[token]", texto)
    texto = re.sub(r"1//[A-Za-z0-9_\-]+", "[refresh]", texto)
    return texto[:180]


def habilitados(cliente: GoogleCalendarClient) -> list[str]:
    return sorted(cliente.enabled_ids())


def listar(cliente: GoogleCalendarClient) -> int:
    ids = habilitados(cliente)
    por_id = {origen.calendar_id: origen for origen in SOURCES}
    try:
        servicio = cliente._service()
        vivos = servicio.calendarList().list().execute().get("items", [])
    except Exception as error:
        print(f"La cuenta no pudo listar calendarios: {mensaje_seguro(error)}")
        return 1
    por_google = {item.get("id", ""): item for item in vivos}
    drive = estado_drive(TOKEN_DRIVE)
    print(f"Calendarios habilitados: {len(ids)}")
    print(f"OAuth Calendar: lectura disponible")
    print(f"OAuth Drive: {'alcances de lectura presentes, sin prueba en línea' if drive.get('conectado') else 'autorización incompleta'}")
    print("Centro: el registro no identifica un centro. El alias es el estudio.")
    print()
    print("alias\tcentro\tlectura\tidentificador")
    for calendar_id in ids:
        origen = por_id.get(calendar_id)
        alias = origen.estudio if origen else "sin alias en el registro"
        item = por_google.get(calendar_id)
        if not item:
            lectura = "no visible para esta cuenta"
        else:
            rol = str(item.get("accessRole") or "")
            lectura = "disponible" if rol in {"reader", "writer", "owner"} else "sin permiso de lectura"
        print(f"{alias}\tno identificado\t{lectura}\t{ocultar(calendar_id)}")
    faltan = [origen.estudio for origen in SOURCES if origen.calendar_id not in set(ids)]
    if faltan:
        print()
        print("Alias del registro que no están habilitados: " + ", ".join(sorted(faltan)))
    return 0


def resolver_calendario(cliente: GoogleCalendarClient, seleccionado: str) -> tuple[str, str]:
    pedido = seleccionado.strip().casefold()
    coincidencias = []
    for calendar_id in habilitados(cliente):
        alias = resolve_study(calendar_id, "").estudio
        if pedido == alias.casefold() or pedido == ocultar(calendar_id).casefold():
            coincidencias.append((calendar_id, alias))
    if len(coincidencias) != 1:
        raise SystemExit("Elegí un alias de la lista. La selección no es única.")
    return coincidencias[0]


def eventos_del_dia(cliente: GoogleCalendarClient, calendar_id: str, dia: date) -> list[RawCalendarEvent]:
    servicio = cliente._service()
    zona = cliente.zone
    inicio = datetime.combine(dia, datetime.min.time(), zona)
    fin = inicio + timedelta(days=1)
    items = []
    pagina = None
    while True:
        respuesta = servicio.events().list(
            calendarId=calendar_id,
            timeMin=inicio.isoformat(),
            timeMax=fin.isoformat(),
            singleEvents=True,
            showDeleted=False,
            maxResults=250,
            **({"pageToken": pagina} if pagina else {}),
        ).execute()
        items.extend(respuesta.get("items") or [])
        pagina = respuesta.get("nextPageToken")
        if not pagina:
            break
    nombre = resolve_study(calendar_id, "").estudio
    eventos = []
    for item in items:
        if item.get("status") == "cancelled":
            continue
        comienzo = _parse_google_moment(item.get("start"), zona)
        if comienzo is None:
            continue
        eventos.append(RawCalendarEvent(
            calendar_id=calendar_id,
            calendar_name=nombre,
            event_id="oculto",
            summary=str(item.get("summary") or ""),
            description=str(item.get("description") or ""),
            start=comienzo,
            end=_parse_google_moment(item.get("end"), zona),
        ))
    return eventos


def alias_en_texto(texto: str, alias_calendario: str) -> str:
    nombres = sorted((origen.estudio for origen in SOURCES if origen.estudio.casefold() != alias_calendario.casefold()), key=len, reverse=True)
    for nombre in nombres:
        if re.search(rf"(?<!\w){re.escape(nombre)}(?!\w)", texto, re.IGNORECASE):
            return nombre
    return ""


def forma_studyflow(evento: RawCalendarEvent) -> dict:
    visita = normalize_event(evento)
    numero = VISITA.search(visita.visita or "")
    mencionado = alias_en_texto(f"{evento.summary}\n{evento.description}", visita.protocolo)
    return {
        "registro": visita.protocolo,
        "protocolo": mencionado,
        "visita": numero.group(0).upper() if numero else "",
        "medico": bool(visita.medico),
        "modalidad": visita.modalidad or "No definida",
        "participante": bool(visita.participante_id),
        "hora": isinstance(evento.start, datetime),
    }


def guias_de(protocolo: str) -> list[dict]:
    servicio = servicio_drive()
    consulta = "name contains 'esquema de visitas' and name contains '%s' and mimeType = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' and trashed = false" % protocolo.replace("'", "\\'")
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
    documentos = []
    for archivo in hallados:
        try:
            secciones = _secciones_docx(servicio, archivo["id"], archivo.get("name") or "", archivo.get("modifiedTime") or "")
        except Exception:
            documentos.append({"secciones": [], "legible": False})
            continue
        documentos.append({
            "legible": True,
            "secciones": [{"alias": item.get("alias") or "", "procedimientos": len(item.get("procedimientos") or [])} for item in secciones],
        })
    return documentos


def cobertura(documentos: list[dict]) -> dict:
    secciones = []
    for documento in documentos:
        for seccion in documento["secciones"]:
            if VISITA.fullmatch(seccion["alias"] or ""):
                secciones.append(seccion)
    por_visita = {}
    for seccion in secciones:
        por_visita.setdefault(seccion["alias"], []).append(seccion["procedimientos"])
    return {
        "documentos": len(documentos),
        "legibles": sum(documento["legible"] for documento in documentos),
        "secciones": len(secciones),
        "procedimientos": sum(seccion["procedimientos"] for seccion in secciones),
        "por_visita": por_visita,
    }


def coincidencia(cita: dict, guia: dict) -> str:
    opciones = guia["por_visita"].get(cita["visita"], [])
    if not cita["visita"]:
        return "sin visita identificable"
    if guia["documentos"] == 0:
        return "protocolo sin documento"
    if len(opciones) == 1 and opciones[0] > 0:
        return "guía única"
    if len(opciones) > 1:
        return "varias secciones"
    return "visita sin sección"


def conciliar(cliente: GoogleCalendarClient, seleccionado: str, dia: date) -> int:
    calendar_id, alias = resolver_calendario(cliente, seleccionado)
    citas = [forma_studyflow(evento) for evento in eventos_del_dia(cliente, calendar_id, dia)]
    protocolos = sorted({cita["protocolo"] for cita in citas if cita["protocolo"]})
    guias = {alias: cobertura(guias_de(alias))}
    for protocolo in protocolos:
        guias[protocolo] = cobertura(guias_de(protocolo))
    modalidades = Counter(cita["modalidad"] for cita in citas)
    print("Informe de conciliación")
    print(f"Calendario: {alias}")
    print(f"Identificador: {ocultar(calendar_id)}")
    print(f"Fecha: {dia.isoformat()}")
    print(f"Eventos: {len(citas)}")
    print(f"Con hora: {sum(cita['hora'] for cita in citas)}")
    print(f"Con médico: {sum(cita['medico'] for cita in citas)}")
    print(f"Con identificador de participante: {sum(cita['participante'] for cita in citas)}")
    print(f"Sin alias de estudio en el texto: {sum(not cita['protocolo'] for cita in citas)}")
    print("Modalidades: " + (", ".join(f"{nombre} {cantidad}" for nombre, cantidad in sorted(modalidades.items())) or "ninguna"))
    print()
    print("Cobertura Drive del alias del calendario")
    calendario = guias[alias]
    print(f"Documentos: {calendario['documentos']}")
    print(f"Documentos legibles: {calendario['legibles']}")
    print(f"Secciones de visita: {calendario['secciones']}")
    print(f"Procedimientos: {calendario['procedimientos']}")
    print()
    print("protocolo\tvisita\teventos\tdocumentos\tsecciones\tprocedimientos\tcoincidencia")
    grupos = {}
    for cita in citas:
        clave = (cita["protocolo"] or "sin alias de estudio", cita["visita"] or "sin visita")
        grupos.setdefault(clave, []).append(cita)
    for (protocolo, visita), filas in sorted(grupos.items()):
        guia = guias.get(protocolo) or guias[alias]
        if protocolo == "sin alias de estudio":
            guia = guias[alias]
        estados = Counter(coincidencia({**fila, "visita": "" if visita == "sin visita" else visita}, guia) for fila in filas)
        secciones = guia["por_visita"].get(visita, [])
        print(
            f"{protocolo}\t{visita}\t{len(filas)}\t{guia['documentos']}\t{len(secciones)}\t"
            f"{sum(secciones)}\t{', '.join(f'{nombre} {cantidad}' for nombre, cantidad in sorted(estados.items()))}"
        )
    return 0


def eventos_del_periodo(cliente: GoogleCalendarClient, calendar_id: str, desde: date, hasta: date) -> list[RawCalendarEvent]:
    servicio = cliente._service()
    zona = cliente.zone
    inicio = datetime.combine(desde, datetime.min.time(), zona)
    fin = datetime.combine(hasta + timedelta(days=1), datetime.min.time(), zona)
    items = []
    pagina = None
    while True:
        respuesta = servicio.events().list(
            calendarId=calendar_id,
            timeMin=inicio.isoformat(),
            timeMax=fin.isoformat(),
            singleEvents=True,
            showDeleted=False,
            maxResults=250,
            **({"pageToken": pagina} if pagina else {}),
        ).execute()
        items.extend(respuesta.get("items") or [])
        pagina = respuesta.get("nextPageToken")
        if not pagina:
            break
    nombre = resolve_study(calendar_id, "").estudio
    eventos = []
    for item in items:
        if item.get("status") == "cancelled":
            continue
        comienzo = _parse_google_moment(item.get("start"), zona)
        if comienzo is None:
            continue
        eventos.append(RawCalendarEvent(
            calendar_id=calendar_id,
            calendar_name=nombre,
            event_id="oculto",
            summary=str(item.get("summary") or ""),
            description=str(item.get("description") or ""),
            start=comienzo,
            end=_parse_google_moment(item.get("end"), zona),
        ))
    return eventos


def fecha_de(evento: RawCalendarEvent, zona) -> date:
    if isinstance(evento.start, datetime):
        return evento.start.astimezone(zona).date()
    return evento.start


def secciones_firmadas(protocolo: str) -> tuple[int, dict]:
    servicio = servicio_drive()
    consulta = "name contains 'esquema de visitas' and name contains '%s' and mimeType = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' and trashed = false" % protocolo.replace("'", "\\'")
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
    por_visita = {}
    for archivo in hallados:
        secciones = _secciones_docx(servicio, archivo["id"], archivo.get("name") or "", archivo.get("modifiedTime") or "")
        for seccion in secciones:
            alias = str(seccion.get("alias") or "").upper()
            if not VISITA.fullmatch(alias):
                continue
            nombres = [str(item.get("nombre") or "").strip() for item in seccion.get("procedimientos") or []]
            nombres = [nombre for nombre in nombres if nombre]
            firma = {hashlib.sha256(nombre.casefold().encode()).hexdigest() for nombre in nombres}
            por_visita.setdefault(alias, []).append({"alias": alias, "procedimientos": len(nombres), "firma": firma})
    return len(hallados), por_visita


def detalle(cliente: GoogleCalendarClient, seleccionado: str, dia: date) -> int:
    calendar_id, alias = resolver_calendario(cliente, seleccionado)
    eventos = eventos_del_dia(cliente, calendar_id, dia)
    eventos.sort(key=lambda evento: evento.start)
    documentos, por_visita = secciones_firmadas(alias)
    filas = []
    for evento in eventos:
        normal = normalize_event(evento)
        etiquetas, _nota = planificar_visitas(evento.summary, evento.description)
        visita = etiquetas[0] if len(etiquetas) == 1 else ""
        hora = evento.start.astimezone(cliente.zone).strftime("%H:%M") if isinstance(evento.start, datetime) else ""
        citado = alias_en_texto(f"{evento.summary}\n{evento.description}", alias)
        cita = {
            "id": f"visita-{len(filas) + 1}",
            "protocolo": normal.protocolo,
            "visita": visita,
            "medico": normal.medico or "",
            "modalidad": normal.modalidad or "",
            "participante": normal.nombre or "",
            "participanteId": normal.participante_id or "",
            "hora": hora,
        }
        filas.append({"cita": cita, "etiquetas": len(etiquetas), "otro_protocolo": citado})
    print("Segunda conciliación")
    print(f"Calendario: {alias}")
    print(f"Fecha: {dia.isoformat()}")
    print(f"Eventos de Calendar: {len(eventos)}")
    print(f"Filas preparadas: {len(filas)}")
    print(f"Documentos de guía: {documentos}")
    print()
    print("n\tvisita\tcorrespondencia\tprocedimientos\tvalidación\tobservaciones")
    correctas = 0
    for indice, fila in enumerate(filas, start=1):
        cita = fila["cita"]
        opciones = por_visita.get(cita["visita"], [])
        cantidad = opciones[0]["procedimientos"] if len(opciones) == 1 else 0
        observaciones = []
        if cita["protocolo"] != alias:
            observaciones.append("el protocolo no es el alias del calendario")
        elif fila["otro_protocolo"]:
            observaciones.append("el texto menciona otro alias de estudio")
        else:
            observaciones.append("protocolo tomado del alias del calendario")
        if fila["etiquetas"] != 1:
            observaciones.append("la visita no queda identificada como un único número")
        if len(opciones) == 1 and cantidad > 0:
            observaciones.append("una sección coincidente")
        elif len(opciones) > 1:
            observaciones.append("varias secciones candidatas")
        elif not cita["visita"]:
            observaciones.append("sin número de visita")
        else:
            observaciones.append("sin sección en la guía")
        mezcla = False
        if len(opciones) == 1:
            for otra, secciones in por_visita.items():
                if otra == cita["visita"] or len(secciones) != 1:
                    continue
                comunes = opciones[0]["firma"] & secciones[0]["firma"]
                if not comunes:
                    continue
                if comunes == opciones[0]["firma"] or comunes == secciones[0]["firma"]:
                    mezcla = True
                    observaciones.append(f"la lista de procedimientos coincide con {otra}")
                else:
                    observaciones.append(f"{len(comunes)} títulos también aparecen en {otra}; las listas no son iguales")
        if not mezcla:
            observaciones.append("no incorpora la lista de otra visita")
        formato = all(campo in cita and isinstance(cita[campo], str) for campo in CAMPOS_CITA)
        if not HORA.fullmatch(cita["hora"]):
            formato = False
            observaciones.append("la hora no tiene formato HH:mm")
        if not cita["medico"]:
            formato = False
            observaciones.append("falta el médico")
        if not cita["participanteId"]:
            formato = False
            observaciones.append("falta el identificador de participante")
        correspondencia = "correcta" if cita["protocolo"] == alias and fila["etiquetas"] == 1 and len(opciones) == 1 and cantidad > 0 and not mezcla else "discrepancia"
        validacion = "válida" if formato and correspondencia == "correcta" else "no válida"
        if correspondencia == "correcta" and validacion == "válida":
            correctas += 1
        print(f"{indice}\t{cita['visita'] or 'sin visita'}\t{correspondencia}\t{cantidad}\t{validacion}\t{'; '.join(observaciones)}")
    print()
    print(f"Coincidencias correctas: {correctas} de {len(filas)}")
    print(f"Discrepancias: {len(filas) - correctas}")
    print(f"Comparación con Calendar: {len(eventos)} eventos originales y {len(filas)} filas")
    return 0


def estado_de_guia(documentos: int, visita: str, opciones: list[dict]) -> tuple[str, int]:
    if documentos == 0:
        return "Protocolo sin vincular", 0
    if not visita:
        return "sin visita identificable", 0
    if len(opciones) > 1:
        return "Guía pendiente de validación", 0
    if len(opciones) == 1 and opciones[0]["procedimientos"] > 0:
        return "Guía vinculada", opciones[0]["procedimientos"]
    return "Visita sin guía en Drive", 0


def mixta(cliente: GoogleCalendarClient, seleccionado: str, dia: date) -> int:
    calendar_id, alias = resolver_calendario(cliente, seleccionado)
    eventos = eventos_del_dia(cliente, calendar_id, dia)
    eventos.sort(key=lambda evento: evento.start)
    documentos, por_visita = secciones_firmadas(alias)
    filas = []
    for evento in eventos:
        normal = normalize_event(evento)
        etiquetas, _nota = planificar_visitas(evento.summary, evento.description)
        visita = etiquetas[0] if len(etiquetas) == 1 else ""
        opciones = por_visita.get(visita, [])
        estado, cantidad = estado_de_guia(documentos, visita, opciones)
        firma = opciones[0]["firma"] if estado == "Guía vinculada" else set()
        filas.append({
            "visita": visita,
            "protocolo_ok": normal.protocolo == alias and not alias_en_texto(f"{evento.summary}\n{evento.description}", alias),
            "etiquetas": len(etiquetas),
            "estado": estado,
            "cantidad": cantidad,
            "firma": firma,
        })
    print("Jornada mixta")
    print(f"Calendario: {alias}")
    print(f"Fecha: {dia.isoformat()}")
    print(f"Eventos: {len(filas)}")
    print(f"Documentos de guía: {documentos}")
    print(f"Con guía única: {sum(fila['estado'] == 'Guía vinculada' for fila in filas)}")
    print(f"Sin guía: {sum(fila['estado'] == 'Visita sin guía en Drive' for fila in filas)}")
    print(f"Procedimientos recuperados: {sum(fila['cantidad'] for fila in filas)}")
    print()
    print("n\tprotocolo\tvisita\testado\tprocedimientos\tobservación")
    ambiguas = 0
    for indice, fila in enumerate(filas, start=1):
        observaciones = []
        if not fila["protocolo_ok"]:
            observaciones.append("protocolo distinto del alias")
            ambiguas += 1
        else:
            observaciones.append("protocolo del alias")
        if fila["etiquetas"] != 1:
            observaciones.append("visita no única")
            ambiguas += 1
        if fila["estado"] == "Guía vinculada":
            otras = [otra["firma"] for otra in filas if otra is not fila and otra["firma"]]
            if any(fila["firma"] == otra for otra in otras):
                observaciones.append("la lista es igual a la de otra visita del día")
                ambiguas += 1
            elif any(fila["firma"] & otra for otra in otras):
                observaciones.append("comparte títulos con otra visita del día; la lista no se copia")
            else:
                observaciones.append("lista propia")
        elif fila["estado"] == "Visita sin guía en Drive":
            if fila["cantidad"] != 0 or fila["firma"]:
                observaciones.append("recibió procedimientos ajenos")
                ambiguas += 1
            else:
                observaciones.append("sin procedimientos heredados")
        elif fila["estado"] == "Guía pendiente de validación":
            observaciones.append("más de una sección; no se recuperan procedimientos")
            ambiguas += 1
        else:
            ambiguas += 1
        print(f"{indice}\t{alias if fila['protocolo_ok'] else 'distinto'}\t{fila['visita'] or 'sin visita'}\t{fila['estado']}\t{fila['cantidad']}\t{'; '.join(observaciones)}")
    print()
    print(f"Ambigüedades: {ambiguas}")
    return 0


def periodo(cliente: GoogleCalendarClient, seleccionado: str, desde: date, hasta: date) -> int:
    if hasta < desde or (hasta - desde).days > 31:
        raise SystemExit("El período no es válido.")
    calendar_id, alias = resolver_calendario(cliente, seleccionado)
    guia = cobertura(guias_de(alias))
    varias = sorted(visita for visita, opciones in guia["por_visita"].items() if len(opciones) > 1)
    unicas = sorted(visita for visita, opciones in guia["por_visita"].items() if len(opciones) == 1)
    eventos = eventos_del_periodo(cliente, calendar_id, desde, hasta)
    por_fecha = {}
    for evento in eventos:
        dia = fecha_de(evento, cliente.zone)
        fila = por_fecha.setdefault(dia, {"eventos": 0, "visitas": 0, "sin_visita": 0, "medicos": set(), "guia": 0, "sin_guia": 0, "multiples": 0, "visitas_distintas": set()})
        fila["eventos"] += 1
        medico = normalize_event(evento).medico
        if medico:
            fila["medicos"].add(hashlib.sha256(medico.casefold().encode()).hexdigest())
        etiquetas, _nota = planificar_visitas(evento.summary, evento.description)
        if not etiquetas:
            fila["sin_visita"] += 1
            fila["sin_guia"] += 1
            continue
        for etiqueta in etiquetas:
            fila["visitas"] += 1
            fila["visitas_distintas"].add(etiqueta)
            opciones = guia["por_visita"].get(etiqueta, [])
            if len(opciones) > 1:
                fila["multiples"] += 1
            elif len(opciones) == 1 and opciones[0] > 0:
                fila["guia"] += 1
            else:
                fila["sin_guia"] += 1
    print("Período de lectura")
    print(f"Calendario: {alias}")
    print(f"Desde: {desde.isoformat()}")
    print(f"Hasta: {hasta.isoformat()}")
    print(f"Eventos: {len(eventos)}")
    print(f"Documentos de guía: {guia['documentos']}")
    print(f"Documentos legibles: {guia['legibles']}")
    print(f"Secciones de visita: {guia['secciones']}")
    print(f"Procedimientos: {guia['procedimientos']}")
    print(f"Visitas con una sección: {len(unicas)}")
    print(f"Visitas con varias secciones: {len(varias)}")
    if varias:
        print("Secciones múltiples: " + ", ".join(varias))
    print()
    print("fecha\teventos\tvisitas\tsin visita\tmédicos\tguía única\tsin guía\tvarias secciones\tvarias visitas y médicos")
    recomendable = None
    for dia in sorted(por_fecha):
        fila = por_fecha[dia]
        medicos = len(fila["medicos"])
        varias_y_medicos = "sí" if fila["visitas"] > 1 and medicos > 1 else "no"
        print(f"{dia.isoformat()}\t{fila['eventos']}\t{fila['visitas']}\t{fila['sin_visita']}\t{medicos}\t{fila['guia']}\t{fila['sin_guia']}\t{fila['multiples']}\t{varias_y_medicos}")
        puntaje = (fila["visitas"] > 1 and medicos > 1, fila["sin_guia"] + fila["multiples"] > 0, fila["guia"] > 0, fila["visitas"], medicos, -abs((dia - desde).days))
        if recomendable is None or puntaje > recomendable[0]:
            recomendable = (puntaje, dia, fila)
    if recomendable:
        dia = recomendable[1]
        fila = recomendable[2]
        print()
        print(f"Jornada recomendada: {dia.isoformat()}")
        print(f"Visitas: {fila['visitas']}")
        print(f"Médicos distintos: {len(fila['medicos'])}")
        print(f"Con guía única: {fila['guia']}")
        print(f"Sin guía o sin visita identificable: {fila['sin_guia']}")
        print(f"Con varias secciones: {fila['multiples']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Conciliación de lectura entre Calendar, Drive y el formato de StudyFlow")
    parser.add_argument("--calendario", help="Alias del calendario habilitado")
    parser.add_argument("--fecha", help="Fecha YYYY-MM-DD o inicio del período")
    parser.add_argument("--hasta", help="Fin del período, YYYY-MM-DD")
    parser.add_argument("--detalle", action="store_true", help="Concilia cada visita de una fecha")
    parser.add_argument("--estados", action="store_true", help="Informa el estado de guía de cada visita")
    args = parser.parse_args()
    cliente = GoogleCalendarClient()
    if not args.calendario and not args.fecha:
        return listar(cliente)
    if not args.calendario or not args.fecha:
        raise SystemExit("Indicá el calendario y la fecha juntos.")
    try:
        dia = date.fromisoformat(args.fecha)
        hasta = date.fromisoformat(args.hasta) if args.hasta else None
    except ValueError:
        raise SystemExit("La fecha tiene que tener formato YYYY-MM-DD.")
    if hasta:
        return periodo(cliente, args.calendario, dia, hasta)
    if args.estados:
        return mixta(cliente, args.calendario, dia)
    if args.detalle:
        return detalle(cliente, args.calendario, dia)
    return conciliar(cliente, args.calendario, dia)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print(f"No se pudo completar la lectura: {mensaje_seguro(error)}")
        sys.exit(1)
