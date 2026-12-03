"""Operación integracion.previsualizar. El resultado permanece en memoria."""

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nucleo import clasificar

RAIZ = Path(__file__).resolve().parents[1]
CONFIG = RAIZ / "config" / "integracion-cemedic.json"
CENTROS_FICTICIOS = {"centro-a", "centro-b", "centro-c"}


def cargar(ruta=CONFIG):
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def calendario_de(config, centro_id, alias):
    if centro_id in CENTROS_FICTICIOS:
        return None, "el centro ficticio no usa la fuente real"
    if centro_id != config.get("centroId") or config.get("datosClinicosPermitidos") is not False:
        return None, "el centro no está habilitado para la previsualización"
    pedido = str(alias or "").strip()
    for fila in config.get("calendarios") or []:
        if fila.get("activo") is True and fila.get("alias") == pedido and fila.get("calendarId"):
            return fila, ""
    return None, "el calendario no está autorizado para el centro"


def previsualizar(data, fuente, previas=None, config=None):
    if data.get("operacion") != "integracion.previsualizar":
        return {"permitido": False, "motivo": "operación desconocida", "escritura": False}
    config = config if config is not None else cargar()
    calendario, motivo = calendario_de(config, data.get("centroId"), data.get("alias"))
    if not calendario:
        return {"permitido": False, "motivo": motivo, "escritura": False, "datosClinicosPermitidos": False, "filas": [], "eliminadas": 0}
    try:
        lectura = fuente(calendario, data.get("fecha"))
    except Exception:
        lectura = {"ok": False}
    resultado = clasificar(lectura, config["centroId"], calendario["calendarId"], previas)
    resultado.update({
        "centroId": config["centroId"],
        "alias": calendario["alias"],
        "fecha": data.get("fecha") or "",
        "operacion": "integracion.previsualizar",
    })
    return resultado


def presentar(resultado):
    if not resultado.get("permitido"):
        print(resultado.get("motivo") or "previsualización rechazada")
        return
    print("Previsualización")
    print(f"Centro: {resultado['centroId']}")
    print(f"Calendario: {resultado['alias']}")
    print(f"Fecha: {resultado['fecha']}")
    print(f"Completa: {'sí' if resultado['completa'] else 'no'}")
    print(f"Altas: {resultado['altas']}")
    print(f"Actualizaciones: {resultado['actualizaciones']}")
    print(f"Sin cambios: {resultado['sinCambios']}")
    print(f"Discrepancias: {resultado['discrepancias']}")
    print(f"Cancelaciones: {resultado['cancelaciones']}")
    print(f"Eliminadas: {resultado['eliminadas']}")
    print()
    print("n\tvisita\testado\tprocedimientos\taccion")
    for indice, fila in enumerate(resultado["filas"], start=1):
        print(f"{indice}\t{fila['visita'] or 'sin visita'}\t{fila['estadoGuia']}\t{fila['procedimientos']}\t{fila['accion']}")


def fuente_real(calendario, fecha):
    sys.path.insert(0, str(RAIZ.parent / "auditoria-lectura"))
    sys.path.insert(0, str(RAIZ.parent / "backend"))
    from datetime import datetime, timedelta

    from app.calendar.google_client import GoogleCalendarClient, _parse_google_moment
    from app.calendar.models import RawCalendarEvent
    from app.calendar.normalizer import normalize_event, planificar_visitas
    from conciliar import alias_en_texto, estado_de_guia, secciones_firmadas

    dia = date.fromisoformat(fecha)
    cliente = GoogleCalendarClient()
    servicio = cliente._service()
    zona = cliente.zone
    inicio = datetime.combine(dia, datetime.min.time(), zona)
    fin = inicio + timedelta(days=1)
    items = []
    pagina = None
    try:
        while True:
            respuesta = servicio.events().list(
                calendarId=calendario["calendarId"],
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
    except Exception:
        return {"ok": False, "completa": False, "eventos": []}
    try:
        documentos, por_visita = secciones_firmadas(calendario["alias"])
    except Exception:
        return {"ok": False, "completa": False, "eventos": []}
    eventos = []
    for item in items:
        comienzo = _parse_google_moment(item.get("start"), zona)
        if comienzo is None or not item.get("id"):
            continue
        crudo = RawCalendarEvent(
            calendar_id=calendario["calendarId"],
            calendar_name=calendario["alias"],
            event_id="oculto",
            summary=str(item.get("summary") or ""),
            description=str(item.get("description") or ""),
            start=comienzo,
            end=_parse_google_moment(item.get("end"), zona),
        )
        normal = normalize_event(crudo)
        etiquetas, _nota = planificar_visitas(crudo.summary, crudo.description)
        visita = etiquetas[0] if len(etiquetas) == 1 else ""
        opciones = por_visita.get(visita, [])
        estado, cantidad = estado_de_guia(documentos, visita, opciones)
        firma = ""
        if estado == "Guía vinculada":
            firma = "".join(sorted(opciones[0]["firma"]))
        eventos.append({
            "eventId": str(item.get("id")),
            "visita": visita,
            "hora": comienzo.astimezone(zona).strftime("%H:%M") if hasattr(comienzo, "astimezone") else "",
            "modalidad": normal.modalidad or "",
            "medico": bool(normal.medico),
            "estadoCita": "cancelada" if item.get("status") == "cancelled" else "programada",
            "estadoGuia": estado,
            "procedimientos": cantidad,
            "firma": firma,
            "etiquetas": len(etiquetas),
            "protocoloOk": normal.protocolo == calendario["alias"] and not alias_en_texto(f"{crudo.summary}\n{crudo.description}", calendario["alias"]),
        })
    return {"ok": True, "completa": True, "eventos": eventos}


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--centro", default="cemedic")
    parser.add_argument("--alias", default="MARITIME HF 0227")
    parser.add_argument("--fecha", required=True)
    args = parser.parse_args()
    pedido = {"operacion": "integracion.previsualizar", "centroId": args.centro, "alias": args.alias, "fecha": args.fecha}
    primera = previsualizar(pedido, fuente_real)
    presentar(primera)
    if not primera.get("permitido"):
        return 1
    segunda = previsualizar(pedido, fuente_real, primera["memoria"])
    print()
    print("Segunda lectura en memoria")
    print(f"Altas: {segunda['altas']}")
    print(f"Actualizaciones: {segunda['actualizaciones']}")
    print(f"Sin cambios: {segunda['sinCambios']}")
    print(f"Discrepancias: {segunda['discrepancias']}")
    print(f"Eliminadas: {segunda['eliminadas']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
