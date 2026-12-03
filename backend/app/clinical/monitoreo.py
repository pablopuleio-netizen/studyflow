"""Guarda metadatos de una lectura. No llama a Alpha y no crea alertas."""

import re
from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .laboratorio import _evolucion_origen, _evoluciones, _instante, _rechazar_personales
from .models import (
    CampoOperativo,
    EventoAuditoria,
    LaboratorioOrigen,
    LecturaOperativa,
    Participante,
    Protocolo,
    VisitaOperativa,
)

_HORA = re.compile(r"^\d{2}:\d{2}(:\d{2})?$")


def aplicar_monitoreo(session: Session, centro_id: int, usuario_id: int, payload: dict) -> dict:
    _rechazar_personales(payload)
    protocolo = session.scalar(select(Protocolo).where(Protocolo.centro_id == centro_id, Protocolo.codigo == str(payload.get("protocolo") or "")))
    if protocolo is None:
        raise HTTPException(status_code=404, detail="el protocolo no está en este centro")
    lectura = LecturaOperativa(centro_id=centro_id, protocolo_id=protocolo.id, leido_en=datetime.now(timezone.utc), actor_id=usuario_id, visitas=0)
    session.add(lectura)
    session.flush()
    cambios = 0
    visitas = 0
    for item in payload.get("visitas") or []:
        codigo = str(item.get("numberInProtocol") or "")
        visita_id = str(item.get("visita_id") or "")
        cruce = str(item.get("crossVersionId") or "")
        participante = session.scalar(select(Participante).where(Participante.centro_id == centro_id, Participante.protocolo_id == protocolo.id, Participante.codigo == codigo))
        if not codigo or not visita_id or not cruce or participante is None:
            continue
        visitas += 1
        cambios += _fecha(session, centro_id, protocolo.id, participante.id, usuario_id, lectura.id, visita_id, cruce, item.get("fecha"))
        cambios += _laboratorios(session, centro_id, protocolo.id, usuario_id, lectura.id, visita_id, item.get("laboratorios") or [])
        cambios += _campos(session, centro_id, protocolo.id, usuario_id, lectura.id, visita_id, item.get("obligatorios_vacios") or [], "obligatorio")
        cambios += _campos(session, centro_id, protocolo.id, usuario_id, lectura.id, visita_id, item.get("horarios") or [], "horario")
        for evo in _evoluciones(item.get("evoluciones") or [], visita_id):
            _evolucion_origen(session, centro_id, protocolo.id, participante.id, usuario_id, evo)
    lectura.visitas = visitas
    session.add(EventoAuditoria(entidad="lectura_operativa", entidad_id=str(lectura.id), accion="lectura", ocurrido_en=lectura.leido_en, actor_id=usuario_id, centro_id=centro_id, antes=None, despues={"visitas": visitas, "cambios": cambios}))
    return {"lectura_id": lectura.id, "visitas": visitas, "cambios": cambios, "alertas": 0}


def _fecha(session, centro_id, protocolo_id, participante_id, actor_id, lectura_id, visita_id, cruce, valor) -> int:
    fecha = _dia(valor)
    fila = session.scalar(select(VisitaOperativa).where(VisitaOperativa.centro_id == centro_id, VisitaOperativa.protocolo_id == protocolo_id, VisitaOperativa.visita_externa == visita_id))
    if fila is None:
        session.add(VisitaOperativa(centro_id=centro_id, protocolo_id=protocolo_id, participante_id=participante_id, visita_externa=visita_id, cruce=cruce, fecha=fecha, significado_fecha="no_confirmado"))
        return 0
    if fila.fecha != fecha:
        _cambio(session, centro_id, actor_id, lectura_id, "visita", visita_id, {"fecha": str(fila.fecha) if fila.fecha else None}, {"fecha": str(fecha) if fecha else None})
        fila.fecha = fecha
        return 1
    return 0


def _laboratorios(session, centro_id, protocolo_id, actor_id, lectura_id, visita_id, filas) -> int:
    cambios = 0
    for item in filas:
        path = str(item.get("path") or "")
        if not path or not item.get("uploaded"):
            continue
        validado = item.get("validated") is True
        validador = item.get("validatedBy") if isinstance(item.get("validatedBy"), str) and len(item["validatedBy"]) <= 64 else None
        fila = session.scalar(select(LaboratorioOrigen).where(LaboratorioOrigen.centro_id == centro_id, LaboratorioOrigen.protocolo_id == protocolo_id, LaboratorioOrigen.path == path, LaboratorioOrigen.visita_externa == visita_id))
        if fila is None:
            session.add(LaboratorioOrigen(centro_id=centro_id, protocolo_id=protocolo_id, visita_externa=visita_id, path=path, uploaded_en=_instante(item["uploaded"]), validado=validado, validado_por=validador))
            continue
        if fila.validado != validado or fila.validado_por != validador:
            _cambio(session, centro_id, actor_id, lectura_id, "laboratorio", path, {"validado": fila.validado, "validado_por": fila.validado_por}, {"validado": validado, "validado_por": validador})
            fila.validado = validado
            fila.validado_por = validador
            fila.uploaded_en = _instante(item["uploaded"])
            cambios += 1
    return cambios


def _campos(session, centro_id, protocolo_id, actor_id, lectura_id, visita_id, filas, clase) -> int:
    cambios = 0
    vistos = set()
    for item in filas:
        formulario = str(item.get("formulario") or "")[:64]
        clave = str(item.get("clave") or "")[:64]
        if not formulario or not clave:
            continue
        hora = item.get("hora") if clase == "horario" and isinstance(item.get("hora"), str) and _HORA.match(item["hora"]) else None
        vacio = hora is None if clase == "horario" else True
        indice = 2
        while (formulario, clave) in vistos:
            clave = f"{str(item.get('clave') or '')[:50]}#{indice}"
            indice += 1
        vistos.add((formulario, clave))
        fila = session.scalar(
            select(CampoOperativo).where(
                CampoOperativo.centro_id == centro_id,
                CampoOperativo.protocolo_id == protocolo_id,
                CampoOperativo.visita_externa == visita_id,
                CampoOperativo.formulario == formulario,
                CampoOperativo.clave == clave,
                CampoOperativo.clase == clase,
            )
        )
        if fila is None:
            session.add(CampoOperativo(centro_id=centro_id, protocolo_id=protocolo_id, visita_externa=visita_id, formulario=formulario, clave=clave, clase=clase, obligatorio=clase == "obligatorio", vacio=vacio, hora=hora))
            continue
        if fila.vacio != vacio or fila.hora != hora:
            _cambio(session, centro_id, actor_id, lectura_id, clase, clave, {"vacio": fila.vacio, "hora": fila.hora}, {"vacio": vacio, "hora": hora})
            fila.vacio = vacio
            fila.hora = hora
            cambios += 1
    if clase == "obligatorio":
        guardados = session.scalars(select(CampoOperativo).where(CampoOperativo.centro_id == centro_id, CampoOperativo.protocolo_id == protocolo_id, CampoOperativo.visita_externa == visita_id, CampoOperativo.clase == clase, CampoOperativo.vacio.is_(True))).all()
        for fila in guardados:
            if (fila.formulario, fila.clave) in vistos:
                continue
            _cambio(session, centro_id, actor_id, lectura_id, clase, fila.clave, {"vacio": True}, {"vacio": False})
            fila.vacio = False
            cambios += 1
    return cambios


def _cambio(session, centro_id, actor_id, lectura_id, tipo, referencia, antes, despues) -> None:
    session.add(EventoAuditoria(entidad=f"monitoreo_{tipo}", entidad_id=str(referencia)[:64], accion="cambio", ocurrido_en=datetime.now(timezone.utc), actor_id=actor_id, centro_id=centro_id, antes=antes, despues={"lectura_id": lectura_id, **despues}))


def aplicar_clasificacion(session: Session, centro_id: int, payload: dict) -> dict:
    """Guarda oculto, incompleto o el día del horario. No guarda la respuesta que decidió la condición."""
    _rechazar_personales(payload)
    actualizados = 0
    for item in payload.get("visibilidad") or []:
        fila = _campo(session, centro_id, item, "obligatorio")
        if fila is None or item.get("visibilidad") not in {"oculto", "incompleto", "indeterminado"}:
            continue
        if fila.visibilidad != item["visibilidad"]:
            fila.visibilidad = item["visibilidad"]
            actualizados += 1
    for item in payload.get("dias") or []:
        fila = _campo(session, centro_id, item, "horario")
        dia = _dia(item.get("dia"))
        if fila is None or dia is None or fila.dia == dia:
            continue
        fila.dia = dia
        actualizados += 1
    return {"actualizados": actualizados, "alertas": 0}


def _campo(session, centro_id, item, clase):
    visita = str(item.get("visita") or "")
    clave = str(item.get("clave") or "")
    if not visita or not clave:
        return None
    return session.scalar(
        select(CampoOperativo).where(
            CampoOperativo.centro_id == centro_id,
            CampoOperativo.visita_externa == visita,
            CampoOperativo.clave == clave,
            CampoOperativo.clase == clase,
        )
    )


def _dia(valor) -> date | None:
    if not isinstance(valor, str) or len(valor) < 10:
        return None
    try:
        return date.fromisoformat(valor[:10])
    except ValueError:
        return None
