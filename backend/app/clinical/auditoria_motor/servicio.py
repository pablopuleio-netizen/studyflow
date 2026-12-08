"""Persistencia, listado y revisión de hallazgos clínicos (Etapa 3)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import HallazgoClinico, HallazgoClinicoEvento
from .catalogo import PARAMETROS_QA_V1, asegurar_catalogo
from .reglas import evaluar_todas

FUENTES_QA = frozenset({"demo", "test"})
ESTADOS_REVISION = frozenset({"pendiente", "en_revision", "justificado", "corregido_en_origen", "falso_positivo"})
ESTADOS_RESUELTOS = frozenset({"justificado", "corregido_en_origen", "falso_positivo"})


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def catalogo_reglas(session: Session) -> list[dict]:
    return asegurar_catalogo(session)


def serializar_hallazgo(h: HallazgoClinico, eventos: list[HallazgoClinicoEvento] | None = None) -> dict:
    return {
        "id": h.id,
        "identidad": h.identidad,
        "regla_codigo": h.regla_codigo,
        "regla_version": h.regla_version,
        "categoria": h.categoria,
        "protocolo": h.protocolo,
        "participante": h.participante,
        "visita": h.visita,
        "visita_origen": h.visita_origen,
        "fecha_clinica": h.fecha_clinica.isoformat() if h.fecha_clinica else None,
        "huella_evidencia": h.huella_evidencia,
        "motivo": h.motivo,
        "valores": h.valores,
        "evidencia": h.evidencia,
        "vigencia": h.vigencia,
        "estado_revision": h.estado_revision,
        "responsable_id": h.responsable_id,
        "observaciones": h.observaciones,
        "detectado_en": h.detectado_en.isoformat() if h.detectado_en else None,
        "evaluado_en": h.evaluado_en.isoformat() if h.evaluado_en else None,
        "fuente_datos": h.fuente_datos,
        "historial": [
            {
                "id": e.id,
                "accion": e.accion,
                "actor_id": e.actor_id,
                "ocurrido_en": e.ocurrido_en.isoformat() if e.ocurrido_en else None,
                "antes": e.antes,
                "despues": e.despues,
            }
            for e in (eventos or [])
        ],
    }


def _evento(session: Session, hallazgo: HallazgoClinico, accion: str, actor_id: int | None, antes, despues, ahora: datetime) -> None:
    session.add(
        HallazgoClinicoEvento(
            centro_id=hallazgo.centro_id,
            hallazgo_id=hallazgo.id,
            accion=accion,
            actor_id=actor_id,
            ocurrido_en=ahora,
            antes=antes,
            despues=despues,
        )
    )


def evaluar_y_materializar(
    session: Session,
    centro_id: int,
    *,
    protocolo: str = "",
    participante: str = "",
    actor_id: int | None = None,
) -> dict:
    """Evalúa solo fuentes QA y materializa hallazgos sin duplicar huellas idénticas."""
    asegurar_catalogo(session)
    ahora = _ahora()
    candidatos = evaluar_todas(
        session,
        centro_id,
        fuentes=FUENTES_QA,
        protocolo=protocolo,
        participante=participante,
    )
    por_identidad = {c["identidad"]: c for c in candidatos}
    vigentes = list(
        session.scalars(
            select(HallazgoClinico).where(
                HallazgoClinico.centro_id == centro_id,
                HallazgoClinico.vigencia == "vigente",
                HallazgoClinico.fuente_datos.in_(list(FUENTES_QA)),
            )
        )
    )
    # Solo marcar no_reproducible dentro del alcance evaluado.
    existentes = list(vigentes)
    if protocolo.strip():
        existentes = [h for h in existentes if h.protocolo == protocolo.strip()]
    if participante.strip():
        existentes = [h for h in existentes if h.participante == participante.strip()]

    creados = 0
    actualizados = 0
    no_repro = 0
    vistos = set()

    for cand in candidatos:
        vistos.add(cand["identidad"])
        fila = session.scalar(
            select(HallazgoClinico).where(
                HallazgoClinico.centro_id == centro_id,
                HallazgoClinico.identidad == cand["identidad"],
            )
        )
        if fila is None:
            fila = HallazgoClinico(
                centro_id=centro_id,
                identidad=cand["identidad"],
                regla_codigo=cand["regla_codigo"],
                regla_version=cand["regla_version"],
                categoria=cand["categoria"],
                protocolo=cand["protocolo"],
                participante=cand["participante"],
                visita=cand["visita"],
                visita_origen=cand["visita_origen"],
                fecha_clinica=cand["fecha_clinica"],
                huella_evidencia=cand["huella_evidencia"],
                motivo=cand["motivo"],
                valores=cand["valores"],
                evidencia=cand["evidencia"],
                vigencia="vigente",
                estado_revision="pendiente",
                detectado_en=ahora,
                evaluado_en=ahora,
                fuente_datos=cand["fuente_datos"],
            )
            session.add(fila)
            session.flush()
            _evento(session, fila, "detectado", actor_id, None, serializar_hallazgo(fila), ahora)
            creados += 1
            continue

        if fila.huella_evidencia == cand["huella_evidencia"]:
            # Idempotente: misma evidencia → no repetir hallazgo; refrescar evaluación.
            fila.evaluado_en = ahora
            fila.vigencia = "vigente"
            actualizados += 1
            continue

        # Evidencia cambió: archivar vigencia del ciclo anterior sin borrar decisión de revisión.
        antes = serializar_hallazgo(fila)
        fila.vigencia = "no_reproducible"
        fila.evaluado_en = ahora
        _evento(session, fila, "evidencia_cambio_archivo", actor_id, antes, serializar_hallazgo(fila), ahora)
        # Nueva identidad si la clave cambió ya viene en cand; si misma identidad con nueva huella,
        # reabrimos como vigente manteniendo historial (nueva detección sobre misma identidad).
        fila.regla_version = cand["regla_version"]
        fila.motivo = cand["motivo"]
        fila.valores = cand["valores"]
        fila.evidencia = cand["evidencia"]
        fila.huella_evidencia = cand["huella_evidencia"]
        fila.fecha_clinica = cand["fecha_clinica"]
        fila.visita = cand["visita"]
        fila.vigencia = "vigente"
        fila.detectado_en = ahora
        # No resetear estado_revision ni observaciones (trazabilidad).
        _evento(session, fila, "redetectado", actor_id, antes, serializar_hallazgo(fila), ahora)
        actualizados += 1

    for fila in existentes:
        if fila.identidad in vistos:
            continue
        antes = serializar_hallazgo(fila)
        fila.vigencia = "no_reproducible"
        fila.evaluado_en = ahora
        _evento(session, fila, "no_reproducible", actor_id, antes, serializar_hallazgo(fila), ahora)
        no_repro += 1

    session.flush()
    return {
        "ok": True,
        "fuentes": sorted(FUENTES_QA),
        "candidatos": len(candidatos),
        "creados": creados,
        "actualizados": actualizados,
        "no_reproducibles": no_repro,
        "nota": "Umbrales orientativos QA — no requisitos clínicos. Sin fuente Alpha.",
    }


def listar_hallazgos(
    session: Session,
    centro_id: int,
    *,
    protocolo: str = "",
    participante: str = "",
    categoria: str = "",
    estado_revision: str = "",
    regla_codigo: str = "",
    vigencia: str = "vigente",
    fecha_desde: str = "",
    fecha_hasta: str = "",
    incluir_historial: bool = False,
) -> dict:
    asegurar_catalogo(session)
    q = select(HallazgoClinico).where(
        HallazgoClinico.centro_id == centro_id,
        HallazgoClinico.fuente_datos.in_(list(FUENTES_QA)),
    )
    if vigencia.strip():
        q = q.where(HallazgoClinico.vigencia == vigencia.strip())
    if protocolo.strip():
        q = q.where(HallazgoClinico.protocolo == protocolo.strip())
    if participante.strip():
        q = q.where(HallazgoClinico.participante == participante.strip())
    if categoria.strip():
        q = q.where(HallazgoClinico.categoria == categoria.strip())
    if estado_revision.strip():
        q = q.where(HallazgoClinico.estado_revision == estado_revision.strip())
    if regla_codigo.strip():
        q = q.where(HallazgoClinico.regla_codigo == regla_codigo.strip())
    if fecha_desde.strip():
        q = q.where(HallazgoClinico.fecha_clinica >= fecha_desde.strip())
    if fecha_hasta.strip():
        q = q.where(HallazgoClinico.fecha_clinica <= fecha_hasta.strip())
    filas = list(session.scalars(q.order_by(HallazgoClinico.detectado_en.desc(), HallazgoClinico.id.desc())))
    items = []
    for h in filas:
        eventos = None
        if incluir_historial:
            eventos = list(
                session.scalars(
                    select(HallazgoClinicoEvento)
                    .where(HallazgoClinicoEvento.hallazgo_id == h.id)
                    .order_by(HallazgoClinicoEvento.ocurrido_en.asc())
                )
            )
        items.append(serializar_hallazgo(h, eventos))
    indicadores = {
        "total": len(items),
        "pendiente": sum(1 for i in items if i["estado_revision"] == "pendiente"),
        "en_revision": sum(1 for i in items if i["estado_revision"] == "en_revision"),
        "justificado": sum(1 for i in items if i["estado_revision"] == "justificado"),
        "corregido_en_origen": sum(1 for i in items if i["estado_revision"] == "corregido_en_origen"),
        "falso_positivo": sum(1 for i in items if i["estado_revision"] == "falso_positivo"),
        "por_categoria": {},
        "por_regla": {},
    }
    for i in items:
        indicadores["por_categoria"][i["categoria"]] = indicadores["por_categoria"].get(i["categoria"], 0) + 1
        indicadores["por_regla"][i["regla_codigo"]] = indicadores["por_regla"].get(i["regla_codigo"], 0) + 1
    # Facetas para filtros desplegables (sobre el mismo alcance de vigencia/fuente).
    facetas_q = select(HallazgoClinico).where(
        HallazgoClinico.centro_id == centro_id,
        HallazgoClinico.fuente_datos.in_(list(FUENTES_QA)),
    )
    if vigencia.strip():
        facetas_q = facetas_q.where(HallazgoClinico.vigencia == vigencia.strip())
    facetas_filas = list(session.scalars(facetas_q))
    protocolos = sorted({f.protocolo for f in facetas_filas if f.protocolo})
    categorias = sorted({f.categoria for f in facetas_filas if f.categoria})
    por_regla_global: dict[str, int] = {}
    for f in facetas_filas:
        por_regla_global[f.regla_codigo] = por_regla_global.get(f.regla_codigo, 0) + 1
    peso = PARAMETROS_QA_V1.get("clin.peso_delta") or {}
    # Contrato compatible con frontend legado (AuditoriaClinica) y Hub Etapa 3.
    umbrales = {
        "peso_delta_kg": peso.get("delta_abs"),
        "peso_delta_pct": peso.get("delta_pct"),
        "nota": "umbrales orientativos QA — no requisitos clínicos",
    }
    return {
        "indicadores": indicadores,
        "hallazgos": items,
        "total": len(items),
        "umbrales": umbrales,
        "no_evaluables": [],
        "fuentes": sorted(FUENTES_QA),
        "facetas": {
            "protocolos": protocolos,
            "categorias": categorias,
            "por_regla": por_regla_global,
            "total_vigentes": len(facetas_filas),
        },
        "nota_umbrales": "Umbrales orientativos de calidad de datos (QA). No son requisitos protocolares ni criterios diagnósticos.",
    }


def obtener_hallazgo(session: Session, centro_id: int, hallazgo_id: int) -> dict:
    h = session.get(HallazgoClinico, hallazgo_id)
    if h is None or h.centro_id != centro_id:
        raise ValueError("hallazgo_inexistente")
    if h.fuente_datos not in FUENTES_QA:
        raise ValueError("hallazgo_fuera_qa")
    eventos = list(
        session.scalars(
            select(HallazgoClinicoEvento)
            .where(HallazgoClinicoEvento.hallazgo_id == h.id)
            .order_by(HallazgoClinicoEvento.ocurrido_en.asc())
        )
    )
    return serializar_hallazgo(h, eventos)


def revisar_hallazgo(
    session: Session,
    centro_id: int,
    hallazgo_id: int,
    *,
    estado_revision: str,
    observaciones: str = "",
    actor_id: int | None = None,
) -> dict:
    estado = str(estado_revision or "").strip()
    if estado not in ESTADOS_REVISION:
        raise ValueError("estado_revision_invalido")
    h = session.get(HallazgoClinico, hallazgo_id)
    if h is None or h.centro_id != centro_id:
        raise ValueError("hallazgo_inexistente")
    if h.fuente_datos not in FUENTES_QA:
        raise ValueError("hallazgo_fuera_qa")
    antes = serializar_hallazgo(h)
    h.estado_revision = estado
    h.observaciones = (observaciones or "")[:500]
    h.responsable_id = actor_id
    h.evaluado_en = _ahora()
    _evento(session, h, "revision", actor_id, antes, serializar_hallazgo(h), h.evaluado_en)
    session.flush()
    return obtener_hallazgo(session, centro_id, hallazgo_id)
