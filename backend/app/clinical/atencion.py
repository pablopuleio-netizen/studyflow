"""Mediciones de la solapa Atención médica."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AtencionMedicion, AtencionNota, MedicionHistorica

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")

VARIABLES = {
    "sistolica": "mmHg",
    "diastolica": "mmHg",
    "fc": "lpm",
    "peso": "kg",
    "talla": "cm",
    "cintura": "cm",
    "cadera": "cm",
    "temperatura": "°C",
    "fr": "rpm",
}

MULTIPLES = {"sistolica", "diastolica", "fc"}


def _numero(valor: str) -> str | None:
    texto = str(valor or "").replace(",", ".").strip()
    if not texto:
        return None
    try:
        float(texto)
    except ValueError:
        return None
    return texto


def _hora(valor: str | None) -> str | None:
    texto = str(valor or "").strip()
    if len(texto) >= 5 and texto[2] == ":":
        return texto[:5]
    return None


def _fila(item: AtencionMedicion) -> dict:
    return {
        "id": item.id,
        "cita_id": item.cita_id,
        "participante": item.participante,
        "protocolo": item.protocolo,
        "visita": item.visita,
        "variable": item.variable,
        "toma": item.toma,
        "valor": item.valor,
        "unidad": item.unidad,
        "hora": item.hora or "",
        "usuario_id": item.usuario_id,
        "actualizado_en": item.actualizado_en.isoformat(),
        "fecha": item.fecha.isoformat(),
    }


def del_dia(session: Session, centro_id: int, fecha: date) -> list[dict]:
    filas = session.scalars(
        select(AtencionMedicion).where(AtencionMedicion.centro_id == centro_id, AtencionMedicion.fecha == fecha)
    )
    return [_fila(item) for item in filas]


def guardar(
    session: Session,
    centro_id: int,
    fecha: date,
    cita_id: str,
    variable: str,
    valor: str,
    usuario_id: int,
    toma: int | None = None,
    hora: str | None = None,
    participante: str = "",
    protocolo: str = "",
    visita: str = "",
    ahora: datetime | None = None,
) -> dict:
    if variable not in VARIABLES:
        raise ValueError("variable desconocida")
    numero = _numero(valor)
    if numero is None:
        raise ValueError("valor inválido")
    momento = ahora or datetime.now(ZONA)
    indice = int(toma or 0)
    if variable in MULTIPLES:
        if indice < 1:
            indice = 1
    else:
        indice = 0
    actual = session.scalar(
        select(AtencionMedicion).where(
            AtencionMedicion.centro_id == centro_id,
            AtencionMedicion.fecha == fecha,
            AtencionMedicion.cita_id == cita_id,
            AtencionMedicion.variable == variable,
            AtencionMedicion.toma == indice,
        )
    )
    if actual is None:
        actual = AtencionMedicion(
            centro_id=centro_id,
            fecha=fecha,
            cita_id=cita_id,
            variable=variable,
            toma=indice,
            valor=numero,
            unidad=VARIABLES[variable],
            hora=_hora(hora),
            usuario_id=usuario_id,
            actualizado_en=momento,
            participante=participante[:64],
            protocolo=protocolo[:80],
            visita=visita[:40],
        )
        session.add(actual)
    else:
        actual.valor = numero
        actual.unidad = VARIABLES[variable]
        actual.hora = _hora(hora) if hora is not None else actual.hora
        actual.usuario_id = usuario_id
        actual.actualizado_en = momento
        if participante:
            actual.participante = participante[:64]
        if protocolo:
            actual.protocolo = protocolo[:80]
        if visita:
            actual.visita = visita[:40]
    session.flush()
    return _fila(actual)


def borrar(
    session: Session,
    centro_id: int,
    fecha: date,
    cita_id: str,
    variable: str,
    toma: int | None = None,
) -> dict:
    indice = int(toma or 0)
    if variable in MULTIPLES and indice < 1:
        indice = 1
    if variable not in MULTIPLES:
        indice = 0
    actual = session.scalar(
        select(AtencionMedicion).where(
            AtencionMedicion.centro_id == centro_id,
            AtencionMedicion.fecha == fecha,
            AtencionMedicion.cita_id == cita_id,
            AtencionMedicion.variable == variable,
            AtencionMedicion.toma == indice,
        )
    )
    if actual is not None:
        session.delete(actual)
        session.flush()
    return {"cita_id": cita_id, "variable": variable, "toma": indice, "eliminado": True}


def altura_previa(session: Session, centro_id: int, participante: str, protocolo: str = "") -> dict | None:
    """Última talla guardada para el participante (Atención médica o histórico Alpha)."""
    id_paciente = (participante or "").strip()
    if not id_paciente:
        return None
    filtros = [AtencionMedicion.centro_id == centro_id, AtencionMedicion.variable == "talla", AtencionMedicion.participante == id_paciente]
    if protocolo.strip():
        filtros.append(AtencionMedicion.protocolo == protocolo.strip())
    propias = list(
        session.scalars(
            select(AtencionMedicion).where(*filtros).order_by(AtencionMedicion.fecha.desc(), AtencionMedicion.actualizado_en.desc())
        )
    )
    if propias:
        primera = propias[0]
        return {
            "valor": primera.valor,
            "unidad": primera.unidad or "cm",
            "fecha": primera.fecha.isoformat(),
            "visita": primera.visita,
            "cita_id": primera.cita_id,
            "origen": "atencion",
        }
    hist_filtros = [MedicionHistorica.centro_id == centro_id, MedicionHistorica.variable == "talla", MedicionHistorica.participante == id_paciente]
    if protocolo.strip():
        hist_filtros.append(MedicionHistorica.protocolo == protocolo.strip())
    historicas = list(
        session.scalars(
            select(MedicionHistorica).where(*hist_filtros).order_by(MedicionHistorica.fecha.desc().nulls_last(), MedicionHistorica.importado_en.desc())
        )
    )
    if not historicas:
        return None
    fila = historicas[0]
    return {
        "valor": fila.valor,
        "unidad": fila.unidad or "cm",
        "fecha": fila.fecha.isoformat() if fila.fecha else None,
        "visita": fila.visita,
        "cita_id": "",
        "origen": "historico",
    }


def _si_no(valor: str | None) -> str:
    texto = str(valor or "").strip().casefold()
    if texto in {"si", "sí", "yes", "true", "1"}:
        return "si"
    if texto in {"no", "false", "0"}:
        return "no"
    return ""


def _nota_vacia(item: AtencionNota) -> bool:
    return not (
        (item.texto or "").strip()
        or (item.detalle or "").strip()
        or (item.eventos_adversos or "").strip()
        or (item.med_concomitante or "").strip()
    )


def _nota(item: AtencionNota) -> dict:
    return {
        "cita_id": item.cita_id,
        "participante": item.participante,
        "protocolo": item.protocolo,
        "visita": item.visita,
        "texto": item.texto or "",
        "eventos_adversos": item.eventos_adversos or "",
        "med_concomitante": item.med_concomitante or "",
        "detalle": item.detalle or "",
        "usuario_id": item.usuario_id,
        "actualizado_en": item.actualizado_en.isoformat(),
        "fecha": item.fecha.isoformat(),
    }


def notas_del_dia(session: Session, centro_id: int, fecha: date) -> list[dict]:
    filas = session.scalars(select(AtencionNota).where(AtencionNota.centro_id == centro_id, AtencionNota.fecha == fecha))
    return [_nota(item) for item in filas if not _nota_vacia(item)]


def guardar_nota(
    session: Session,
    centro_id: int,
    fecha: date,
    cita_id: str,
    texto: str,
    usuario_id: int,
    participante: str = "",
    protocolo: str = "",
    visita: str = "",
    eventos_adversos: str | None = None,
    med_concomitante: str | None = None,
    detalle: str | None = None,
    ahora: datetime | None = None,
) -> dict:
    momento = ahora or datetime.now(ZONA)
    limpio = str(texto or "").strip()
    detalle_limpio = str(detalle if detalle is not None else "").strip() if detalle is not None else None
    ea = _si_no(eventos_adversos) if eventos_adversos is not None else None
    med = _si_no(med_concomitante) if med_concomitante is not None else None
    actual = session.scalar(
        select(AtencionNota).where(
            AtencionNota.centro_id == centro_id,
            AtencionNota.fecha == fecha,
            AtencionNota.cita_id == cita_id,
        )
    )
    if actual is None:
        actual = AtencionNota(
            centro_id=centro_id,
            fecha=fecha,
            cita_id=cita_id,
            texto=limpio,
            eventos_adversos=ea or "",
            med_concomitante=med or "",
            detalle=detalle_limpio if detalle_limpio is not None else "",
            usuario_id=usuario_id,
            actualizado_en=momento,
            participante=participante[:64],
            protocolo=protocolo[:80],
            visita=visita[:40],
        )
        session.add(actual)
    else:
        actual.texto = limpio
        if ea is not None:
            actual.eventos_adversos = ea
        if med is not None:
            actual.med_concomitante = med
        if detalle_limpio is not None:
            actual.detalle = detalle_limpio
        actual.usuario_id = usuario_id
        actual.actualizado_en = momento
        if participante:
            actual.participante = participante[:64]
        if protocolo:
            actual.protocolo = protocolo[:80]
        if visita:
            actual.visita = visita[:40]
    session.flush()
    if _nota_vacia(actual):
        session.delete(actual)
        session.flush()
        return {
            "cita_id": cita_id,
            "texto": "",
            "eventos_adversos": "",
            "med_concomitante": "",
            "detalle": "",
            "eliminado": True,
        }
    return _nota(actual)
