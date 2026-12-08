"""Jornada vinculada: cierre W72 + inicio Extensión V1. Conserva IDs al reimportar Calendar."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import JornadaVinculo


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _serializar(fila: JornadaVinculo) -> dict:
    return {
        "jornada_id": fila.jornada_id,
        "fecha": fila.fecha,
        "cita_cierre_id": fila.cita_cierre_id,
        "cita_inicio_id": fila.cita_inicio_id,
        "participante_cierre": fila.participante_cierre,
        "participante_extension": fila.participante_extension,
        "confirmada": bool(fila.confirmada),
        "extension_pendiente": not bool((fila.participante_extension or "").strip()),
    }


def jornadas_del_dia(session: Session, centro_id: int, fecha: str) -> list[dict]:
    filas = session.scalars(
        select(JornadaVinculo).where(JornadaVinculo.centro_id == centro_id, JornadaVinculo.fecha == fecha)
    ).all()
    return [_serializar(fila) for fila in filas]


def asegurar_jornada_desde_agenda(
    session: Session,
    centro_id: int,
    fecha: str,
    jornada_id: str,
    cita_cierre_id: str,
    cita_inicio_id: str,
    participante_cierre: str,
    usuario_id: int | None = None,
) -> JornadaVinculo:
    """Crea o actualiza el vínculo sin pisar un ID de extensión ya confirmado."""
    fila = session.scalar(
        select(JornadaVinculo).where(JornadaVinculo.centro_id == centro_id, JornadaVinculo.jornada_id == jornada_id)
    )
    ahora = _ahora()
    if fila is None:
        fila = JornadaVinculo(
            centro_id=centro_id,
            jornada_id=jornada_id,
            fecha=fecha,
            cita_cierre_id=cita_cierre_id,
            cita_inicio_id=cita_inicio_id,
            participante_cierre=(participante_cierre or "").strip(),
            participante_extension="",
            confirmada=True,
            usuario_id=usuario_id,
            registrada_en=ahora,
            actualizada_en=ahora,
        )
        session.add(fila)
        session.flush()
        return fila
    fila.fecha = fecha or fila.fecha
    fila.cita_cierre_id = cita_cierre_id or fila.cita_cierre_id
    fila.cita_inicio_id = cita_inicio_id or fila.cita_inicio_id
    if participante_cierre.strip():
        fila.participante_cierre = participante_cierre.strip()
    fila.confirmada = True
    fila.actualizada_en = ahora
    if usuario_id is not None:
        fila.usuario_id = usuario_id
    session.flush()
    return fila


def confirmar_jornada(
    session: Session,
    centro_id: int,
    usuario_id: int,
    jornada_id: str,
    fecha: str,
    cita_cierre_id: str,
    cita_inicio_id: str,
    participante_cierre: str = "",
    participante_extension: str = "",
) -> dict:
    fila = session.scalar(
        select(JornadaVinculo).where(JornadaVinculo.centro_id == centro_id, JornadaVinculo.jornada_id == jornada_id)
    )
    ahora = _ahora()
    if fila is None:
        fila = JornadaVinculo(
            centro_id=centro_id,
            jornada_id=jornada_id,
            fecha=fecha,
            cita_cierre_id=cita_cierre_id,
            cita_inicio_id=cita_inicio_id,
            participante_cierre=(participante_cierre or "").strip(),
            participante_extension=(participante_extension or "").strip(),
            confirmada=True,
            usuario_id=usuario_id,
            registrada_en=ahora,
            actualizada_en=ahora,
        )
        session.add(fila)
    else:
        fila.fecha = fecha or fila.fecha
        fila.cita_cierre_id = cita_cierre_id or fila.cita_cierre_id
        fila.cita_inicio_id = cita_inicio_id or fila.cita_inicio_id
        if participante_cierre.strip():
            fila.participante_cierre = participante_cierre.strip()
        if participante_extension.strip():
            fila.participante_extension = participante_extension.strip()
        fila.confirmada = True
        fila.usuario_id = usuario_id
        fila.actualizada_en = ahora
    session.flush()
    return _serializar(fila)


def completar_id_extension(
    session: Session,
    centro_id: int,
    usuario_id: int,
    jornada_id: str,
    participante_extension: str,
) -> dict:
    fila = session.scalar(
        select(JornadaVinculo).where(JornadaVinculo.centro_id == centro_id, JornadaVinculo.jornada_id == jornada_id)
    )
    if fila is None:
        raise ValueError("no hay una jornada vinculada para completar el ID de extensión")
    extension = (participante_extension or "").strip()
    if not extension:
        raise ValueError("indicá el ID de extensión")
    fila.participante_extension = extension
    fila.confirmada = True
    fila.usuario_id = usuario_id
    fila.actualizada_en = _ahora()
    session.flush()
    return _serializar(fila)


def aplicar_vinculos_a_visitas(session: Session, centro_id: int, fecha: str, visits: list) -> None:
    """Aplica IDs de cierre/extensión guardados. No duplica citas al reimportar."""
    if not visits:
        return
    mapa = {
        fila.jornada_id: fila
        for fila in session.scalars(
            select(JornadaVinculo).where(JornadaVinculo.centro_id == centro_id, JornadaVinculo.fecha == fecha)
        ).all()
    }
    por_jornada: dict[str, list] = {}
    for visit in visits:
        jid = (getattr(visit, "jornada_id", None) or "").strip()
        if not jid:
            continue
        por_jornada.setdefault(jid, []).append(visit)

    for jornada_id, grupo in por_jornada.items():
        cierre = next((v for v in grupo if getattr(v, "jornada_orden", 0) == 0 or "cierre" in (v.visit or "").casefold()), None)
        inicio = next((v for v in grupo if getattr(v, "jornada_orden", 0) == 1 or "extensi" in (v.visit or "").casefold()), None)
        if cierre is None or inicio is None:
            continue
        id_cierre = (cierre.participant_id or "").strip()
        fila = mapa.get(jornada_id)
        if fila is None:
            fila = asegurar_jornada_desde_agenda(
                session,
                centro_id,
                fecha,
                jornada_id,
                cierre.id,
                inicio.id,
                id_cierre,
            )
            mapa[jornada_id] = fila
        else:
            asegurar_jornada_desde_agenda(
                session,
                centro_id,
                fecha,
                jornada_id,
                cierre.id,
                inicio.id,
                id_cierre or fila.participante_cierre,
            )
        if fila.participante_cierre:
            cierre.participant_id = fila.participante_cierre
        else:
            fila.participante_cierre = id_cierre
        # Extensión: ID pendiente hasta que Coordinación lo complete.
        if fila.participante_extension.strip():
            inicio.participant_id = fila.participante_extension.strip()
            inicio.identifier_status = "confirmado"
        else:
            inicio.participant_id = ""
            inicio.identifier_status = "pendiente_extension"
