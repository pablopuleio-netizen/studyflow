"""Catálogo local de protocolos ya descargados de Alpha."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .models import CatalogoAlphaProtocolo, InventarioAlphaConsulta, MedicionHistorica
from .protocolo_identidad import resolver_protocolo

_SEMBRADOS: set[int] = set()


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def registrar(
    session: Session,
    centro_id: int,
    *,
    codigo: str,
    alpha_id: str,
    etiqueta: str = "",
    participantes: int | None = None,
    visitas: int | None = None,
    ahora: datetime | None = None,
) -> CatalogoAlphaProtocolo | None:
    alpha = str(alpha_id or "").strip()
    nombre = str(codigo or "").strip()
    if not alpha or not nombre:
        return None
    ahora = ahora or _ahora()
    identidad = resolver_protocolo(session, centro_id, nombre)
    canon = identidad.codigo_canonico or nombre
    etiqueta_txt = (etiqueta or identidad.etiqueta_recibida or nombre).strip()[:120]
    filas = list(session.scalars(
        select(CatalogoAlphaProtocolo).where(
            CatalogoAlphaProtocolo.centro_id == centro_id,
            or_(
                CatalogoAlphaProtocolo.alpha_id == alpha,
                CatalogoAlphaProtocolo.codigo == canon,
            ),
        )
    ))
    fila = next((f for f in filas if f.alpha_id == alpha), None) or (filas[0] if filas else None)
    for extra in filas:
        if extra is not fila:
            session.delete(extra)
    if fila is None:
        fila = CatalogoAlphaProtocolo(
            centro_id=centro_id,
            codigo=canon,
            alpha_id=alpha,
            etiqueta=etiqueta_txt,
            participantes=int(participantes or 0),
            visitas=int(visitas or 0),
            actualizado_en=ahora,
        )
        session.add(fila)
    else:
        fila.codigo = canon
        fila.alpha_id = alpha
        if etiqueta_txt:
            fila.etiqueta = etiqueta_txt
        if participantes is not None:
            fila.participantes = int(participantes)
        if visitas is not None:
            fila.visitas = int(visitas)
        fila.actualizado_en = ahora
    session.flush()
    return fila


def _ya_catalogado(session: Session, centro_id: int, alpha_id: str) -> bool:
    return session.scalar(
        select(CatalogoAlphaProtocolo.id).where(
            CatalogoAlphaProtocolo.centro_id == centro_id,
            CatalogoAlphaProtocolo.alpha_id == alpha_id,
        ).limit(1)
    ) is not None


def asegurar(session: Session, centro_id: int) -> None:
    """Arma el catálogo con lo ya descargado, una vez por proceso y centro."""
    if centro_id in _SEMBRADOS:
        return
    consultas = session.scalars(
        select(InventarioAlphaConsulta)
        .where(InventarioAlphaConsulta.centro_id == centro_id)
        .order_by(InventarioAlphaConsulta.consultado_en.desc())
    )
    for consulta in consultas:
        alpha = str(consulta.protocolo_alpha_id or "").strip()
        if not alpha.isdigit() or _ya_catalogado(session, centro_id, alpha):
            continue
        registrar(
            session,
            centro_id,
            codigo=consulta.protocolo or alpha,
            alpha_id=alpha,
            etiqueta=consulta.protocolo or "",
            participantes=consulta.participantes,
            visitas=consulta.visitas,
            ahora=consulta.consultado_en,
        )
    grupos = session.execute(
        select(
            MedicionHistorica.protocolo,
            func.count(func.distinct(MedicionHistorica.participante)),
            func.count(func.distinct(MedicionHistorica.visita_origen)),
        )
        .where(MedicionHistorica.centro_id == centro_id)
        .group_by(MedicionHistorica.protocolo)
    )
    for protocolo, participantes, visitas in grupos:
        codigo = str(protocolo or "").strip()
        if not codigo or _ya_catalogado(session, centro_id, codigo):
            continue
        ya_codigo = session.scalar(
            select(CatalogoAlphaProtocolo.id).where(
                CatalogoAlphaProtocolo.centro_id == centro_id,
                CatalogoAlphaProtocolo.codigo == codigo,
            ).limit(1)
        )
        if ya_codigo is not None:
            continue
        registrar(
            session,
            centro_id,
            codigo=codigo,
            alpha_id=codigo,
            participantes=int(participantes or 0),
            visitas=int(visitas or 0),
        )
    _SEMBRADOS.add(centro_id)


def _etiqueta_util(etiqueta: str, codigo: str) -> bool:
    texto = (etiqueta or "").strip()
    if not texto or texto.isdigit():
        return False
    if texto.casefold() == (codigo or "").strip().casefold():
        return False
    if texto.casefold().startswith("alpha "):
        return False
    return True


def completar_etiquetas(session: Session, centro_id: int) -> None:
    """Pone el nombre del protocolo al lado del id numérico de Alpha."""
    filas = list(session.scalars(
        select(CatalogoAlphaProtocolo).where(CatalogoAlphaProtocolo.centro_id == centro_id)
    ))
    if not filas:
        return
    grupos = session.execute(
        select(
            MedicionHistorica.protocolo,
            MedicionHistorica.protocolo_etiqueta_alpha,
            func.count(),
        )
        .where(
            MedicionHistorica.centro_id == centro_id,
            MedicionHistorica.protocolo_etiqueta_alpha.is_not(None),
        )
        .group_by(MedicionHistorica.protocolo, MedicionHistorica.protocolo_etiqueta_alpha)
    )
    por_codigo: dict[str, dict[str, int]] = {}
    for protocolo, etiqueta, total in grupos:
        codigo = str(protocolo or "").strip()
        nombre = str(etiqueta or "").strip()
        if not codigo or not _etiqueta_util(nombre, codigo):
            continue
        por_codigo.setdefault(codigo.casefold(), {})
        por_codigo[codigo.casefold()][nombre] = por_codigo[codigo.casefold()].get(nombre, 0) + int(total or 0)
    cambio = False
    for fila in filas:
        conteos: dict[str, int] = {}
        for clave in {fila.codigo.casefold(), str(fila.alpha_id or "").casefold()}:
            for nombre, total in por_codigo.get(clave, {}).items():
                conteos[nombre] = conteos.get(nombre, 0) + total
        if not conteos:
            continue
        mejor = max(conteos.items(), key=lambda item: (item[1], -len(item[0])))[0][:120]
        if not _etiqueta_util(mejor, fila.codigo):
            continue
        if _etiqueta_util(fila.etiqueta, fila.codigo):
            continue
        fila.etiqueta = mejor
        cambio = True
    if cambio:
        session.flush()


def buscar(session: Session, centro_id: int, q: str = "") -> list[dict]:
    asegurar(session, centro_id)
    completar_etiquetas(session, centro_id)
    texto = (q or "").strip()
    consulta = select(CatalogoAlphaProtocolo).where(CatalogoAlphaProtocolo.centro_id == centro_id)
    if texto:
        like = f"%{texto}%"
        consulta = consulta.where(
            or_(
                CatalogoAlphaProtocolo.codigo.ilike(like),
                CatalogoAlphaProtocolo.etiqueta.ilike(like),
                CatalogoAlphaProtocolo.alpha_id == texto,
            )
        )
    filas = session.scalars(consulta.order_by(CatalogoAlphaProtocolo.codigo)).all()
    return [
        {
            "codigo": fila.codigo,
            "alpha_id": fila.alpha_id,
            "etiqueta": fila.etiqueta,
            "participantes": fila.participantes,
            "visitas": fila.visitas,
            "actualizado_en": fila.actualizado_en.isoformat() if fila.actualizado_en else None,
        }
        for fila in filas
    ]
