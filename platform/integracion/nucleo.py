"""Previsualización en memoria. No escribe Firestore, Calendar, Drive ni Alpha."""

import hashlib

ESTADOS_SIN_PROCEDIMIENTOS = {
    "Visita sin guía en Drive",
    "Guía pendiente de validación",
    "Protocolo sin vincular",
    "sin visita identificable",
}


def cita_id(centro_id, calendar_id, event_id):
    digest = hashlib.sha256(f"{centro_id}|{calendar_id}|{event_id}".encode()).hexdigest()
    return f"cit_{digest[:20]}"


def huella(fila):
    texto = "|".join([
        fila["visita"],
        fila["hora"],
        fila["modalidad"],
        "con médico" if fila["medico"] else "sin médico",
        fila["estadoGuia"],
        str(fila["procedimientos"]),
        fila["firma"],
        fila["estadoCita"],
    ])
    return hashlib.sha256(texto.encode()).hexdigest()


def clasificar(lectura, centro_id, calendar_id, previas=None):
    anteriores = dict(previas or {})
    if not lectura.get("ok", False):
        return {
            "permitido": False,
            "motivo": "la fuente no está disponible",
            "conservada": True,
            "completa": False,
            "escritura": False,
            "datosClinicosPermitidos": False,
            "altas": 0,
            "actualizaciones": 0,
            "sinCambios": 0,
            "discrepancias": 0,
            "cancelaciones": 0,
            "eliminadas": 0,
            "filas": [],
            "memoria": anteriores,
        }
    completa = bool(lectura.get("completa"))
    vistos = set()
    filas = []
    for evento in lectura.get("eventos") or []:
        event_id = str(evento.get("eventId") or "")
        if not event_id or event_id in vistos:
            continue
        vistos.add(event_id)
        identificador = cita_id(centro_id, calendar_id, event_id)
        estado_guia = evento.get("estadoGuia") or "sin visita identificable"
        cantidad = int(evento.get("procedimientos") or 0)
        if estado_guia in ESTADOS_SIN_PROCEDIMIENTOS or evento.get("estadoCita") == "cancelada":
            cantidad = 0
        fila = {
            "citaId": identificador,
            "visita": evento.get("visita") or "",
            "hora": evento.get("hora") or "",
            "modalidad": evento.get("modalidad") or "",
            "medico": bool(evento.get("medico")),
            "estadoGuia": estado_guia,
            "procedimientos": cantidad,
            "firma": "" if cantidad == 0 else str(evento.get("firma") or ""),
            "estadoCita": "cancelada" if evento.get("estadoCita") == "cancelada" else "programada",
        }
        firma = huella(fila)
        previa = anteriores.get(identificador)
        discrepancia = (
            not evento.get("protocoloOk")
            or int(evento.get("etiquetas") or 0) != 1
            or estado_guia in ESTADOS_SIN_PROCEDIMIENTOS
        )
        if previa and previa.get("huella") == firma:
            accion = "sin cambios"
        elif fila["estadoCita"] == "cancelada":
            accion = "cancelación"
        elif discrepancia:
            accion = "discrepancia"
        elif not previa:
            accion = "alta"
        else:
            accion = "actualización"
        if previa and previa.get("firmaGuia") == fila["firma"] and previa.get("estadoGuia") == estado_guia:
            version = previa.get("versionGuia") or 1
        elif previa:
            version = (previa.get("versionGuia") or 1) + 1
        else:
            version = 1
        filas.append({**fila, "accion": accion, "huella": firma, "versionGuia": version})
    memoria = dict(anteriores)
    if completa:
        for identificador in list(memoria):
            if identificador not in {fila["citaId"] for fila in filas}:
                memoria[identificador] = {**memoria[identificador], "estadoCita": "eliminada", "accion": "eliminada"}
    for fila in filas:
        memoria[fila["citaId"]] = {
            "huella": fila["huella"],
            "visita": fila["visita"],
            "firmaGuia": fila["firma"],
            "estadoGuia": fila["estadoGuia"],
            "procedimientos": fila["procedimientos"],
            "estadoCita": fila["estadoCita"],
            "versionGuia": fila["versionGuia"],
            "accion": fila["accion"],
        }
    def contar(accion):
        return sum(fila["accion"] == accion for fila in filas)
    eliminadas = sum(item.get("accion") == "eliminada" for item in memoria.values()) if completa else 0
    return {
        "permitido": True,
        "motivo": "previsualización" if completa else "lectura incompleta",
        "conservada": not completa,
        "completa": completa,
        "escritura": False,
        "datosClinicosPermitidos": False,
        "altas": contar("alta"),
        "actualizaciones": contar("actualización"),
        "sinCambios": contar("sin cambios"),
        "discrepancias": contar("discrepancia"),
        "cancelaciones": contar("cancelación"),
        "eliminadas": eliminadas,
        "filas": [{clave: fila[clave] for clave in ("citaId", "visita", "hora", "modalidad", "medico", "estadoGuia", "procedimientos", "versionGuia", "accion")} for fila in filas],
        "memoria": memoria,
    }
