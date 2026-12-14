"""Persistencia y series de resultados de laboratorio (Etapa 4A).

Reglas duras:
- No inferir valores, unidades, rangos ni CS/NCS.
- Ausente ≠ normal.
- No convertir unidades sin equivalencia validada (esta versión no convierte).
- CS/NCS solo si viene documentado por médico en el payload.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .laboratorio_catalogo import analitos, etiqueta, listar_analitos, normalizar_codigo
from .models import ResultadoLaboratorio, ResultadoLaboratorioRevision
from .protocolo_identidad import resolver_protocolo

FUENTES_QA = frozenset({"demo", "test"})
TIPOS_RESULTADO = frozenset({"numerico", "categorico", "operador"})
LAB_ORIGEN = frozenset({"central", "local"})


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(valor) -> datetime | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    texto = str(valor).strip()
    try:
        dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _parse_date(valor) -> date | None:
    if valor is None or valor == "":
        return None
    if isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    if isinstance(valor, datetime):
        return valor.date()
    texto = str(valor).strip()[:10]
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


def _numero(valor) -> float | None:
    if valor is None or valor == "":
        return None
    try:
        return float(str(valor).replace(",", ".").strip())
    except ValueError:
        return None


def _identidad(
    protocolo: str,
    participante: str,
    visita_origen: str,
    parametro_codigo: str,
    extraccion_en: datetime | None,
    resultado_en: date | None,
    laboratorio_origen: str | None,
) -> str:
    clave = "|".join([
        protocolo.strip(),
        participante.strip(),
        visita_origen.strip(),
        parametro_codigo.strip(),
        extraccion_en.isoformat() if extraccion_en else "",
        resultado_en.isoformat() if resultado_en else "",
        (laboratorio_origen or "").strip(),
    ])
    return hashlib.sha256(clave.encode("utf-8")).hexdigest()[:40]


def _snapshot(fila: ResultadoLaboratorio) -> dict:
    return {
        "protocolo": fila.protocolo,
        "participante": fila.participante,
        "visita": fila.visita,
        "visita_origen": fila.visita_origen,
        "parametro_original": fila.parametro_original,
        "parametro_codigo": fila.parametro_codigo,
        "tipo_resultado": fila.tipo_resultado,
        "valor": fila.valor,
        "valor_numerico": fila.valor_numerico,
        "operador": fila.operador,
        "unidad_original": fila.unidad_original,
        "unidad_normalizada": fila.unidad_normalizada,
        "ref_min": fila.ref_min,
        "ref_max": fila.ref_max,
        "ref_texto": fila.ref_texto,
        "laboratorio_origen": fila.laboratorio_origen,
        "tipo_muestra": fila.tipo_muestra,
        "extraccion_en": fila.extraccion_en.isoformat() if fila.extraccion_en else None,
        "resultado_en": fila.resultado_en.isoformat() if fila.resultado_en else None,
        "anormal_informado": fila.anormal_informado,
        "cs_ncs": fila.cs_ncs,
        "es_basal": fila.es_basal,
        "identidad": fila.identidad,
        "origen_id": fila.origen_id,
        "fuente": fila.fuente,
        "disponibilidad": fila.disponibilidad,
        "referencia_origen": fila.referencia_origen,
        "importado_en": fila.importado_en.isoformat() if fila.importado_en else None,
    }


def serializar(fila: ResultadoLaboratorio) -> dict:
    fuera_rango = None
    if (
        fila.valor_numerico is not None
        and fila.disponibilidad != "nd"
        and (fila.ref_min is not None or fila.ref_max is not None)
    ):
        bajo = fila.ref_min is not None and fila.valor_numerico < fila.ref_min
        alto = fila.ref_max is not None and fila.valor_numerico > fila.ref_max
        fuera_rango = bool(bajo or alto)
    return {
        **_snapshot(fila),
        "id": fila.id,
        "etiqueta": etiqueta(fila.parametro_codigo),
        "fuera_de_rango_referencia": fuera_rango,
        "nota_fuera_rango": (
            "Comparación con límites informados en el resultado; no es hallazgo de inconsistencia de datos."
            if fuera_rango is not None
            else None
        ),
    }


def incorporar(
    session: Session,
    centro_id: int,
    payload: dict[str, Any],
    *,
    actor_id: int | None = None,
) -> ResultadoLaboratorio:
    """Upsert por origen_id. Reemplazo → revisión append-only. No infiere campos ausentes."""
    origen_id = str(payload.get("origen_id") or "").strip()
    if not origen_id:
        raise ValueError("origen_id requerido")

    protocolo_bruto = str(payload.get("protocolo") or "").strip()
    participante = str(payload.get("participante") or "").strip()
    visita = str(payload.get("visita") or "").strip()
    visita_origen = str(payload.get("visita_origen") or visita or "").strip()
    if not protocolo_bruto or not participante or not visita_origen:
        raise ValueError("protocolo, participante y visita_origen requeridos")

    identidad_proto = resolver_protocolo(session, centro_id, protocolo_bruto)
    protocolo = identidad_proto.codigo_canonico

    parametro_original = str(payload.get("parametro_original") or payload.get("parametro") or "").strip()
    if not parametro_original:
        raise ValueError("parametro_original requerido")

    codigo_payload = str(payload.get("parametro_codigo") or "").strip()
    codigo = codigo_payload or normalizar_codigo(parametro_original)
    if not codigo:
        # Analito no catalogado: se conserva como código estable del texto original
        # (arquitectura extensible; no se rechaza ni se inventa mapeo clínico).
        codigo = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in parametro_original.casefold())[:64] or "desconocido"

    tipo = str(payload.get("tipo_resultado") or "numerico").strip().casefold()
    if tipo not in TIPOS_RESULTADO:
        tipo = "numerico"

    valor = payload.get("valor")
    if valor is None or str(valor).strip() == "":
        disponibilidad = "nd"
        valor_str = ""
        valor_num = None
    else:
        disponibilidad = str(payload.get("disponibilidad") or "si").strip().casefold() or "si"
        valor_str = str(valor).strip()
        valor_num = _numero(payload.get("valor_numerico")) if "valor_numerico" in payload else _numero(valor_str)

    operador = str(payload["operador"]).strip() if payload.get("operador") not in (None, "") else None
    unidad_original = str(payload["unidad_original"]).strip() if payload.get("unidad_original") not in (None, "") else (
        str(payload["unidad"]).strip() if payload.get("unidad") not in (None, "") else None
    )
    # Normalizada solo si el payload la aporta explícitamente (sin conversión automática).
    unidad_normalizada = None
    if payload.get("unidad_normalizada") not in (None, ""):
        unidad_normalizada = str(payload["unidad_normalizada"]).strip()

    ref_min = _numero(payload.get("ref_min")) if "ref_min" in payload else None
    ref_max = _numero(payload.get("ref_max")) if "ref_max" in payload else None
    ref_texto = str(payload["ref_texto"]).strip() if payload.get("ref_texto") not in (None, "") else None

    lab_origen = str(payload.get("laboratorio_origen") or "").strip().casefold() or None
    if lab_origen and lab_origen not in LAB_ORIGEN:
        lab_origen = None

    tipo_muestra = str(payload["tipo_muestra"]).strip() if payload.get("tipo_muestra") not in (None, "") else None
    extraccion_en = _parse_dt(payload.get("extraccion_en"))
    resultado_en = _parse_date(payload.get("resultado_en"))

    anormal = payload.get("anormal_informado")
    if anormal is not None and not isinstance(anormal, bool):
        anormal = str(anormal).strip().casefold() in {"1", "true", "si", "sí", "yes"}

    cs_ncs = None
    if payload.get("cs_ncs") not in (None, ""):
        # Solo se acepta si viene documentado; no se calcula.
        cs = str(payload["cs_ncs"]).strip().upper()
        if cs in {"CS", "NCS"}:
            cs_ncs = cs

    es_basal = bool(payload.get("es_basal")) if payload.get("es_basal") is not None else False
    fuente = str(payload.get("fuente") or "demo").strip().casefold() or "demo"
    referencia_origen = str(payload["referencia_origen"]).strip() if payload.get("referencia_origen") not in (None, "") else None
    importado_en = _parse_dt(payload.get("importado_en")) or _ahora()

    identidad = str(payload.get("identidad") or "").strip() or _identidad(
        protocolo, participante, visita_origen, codigo, extraccion_en, resultado_en, lab_origen
    )

    vigente = session.scalar(
        select(ResultadoLaboratorio).where(
            ResultadoLaboratorio.centro_id == centro_id,
            ResultadoLaboratorio.origen_id == origen_id,
        )
    )

    campos = dict(
        protocolo=protocolo,
        participante=participante,
        visita=visita or visita_origen,
        visita_origen=visita_origen,
        parametro_original=parametro_original,
        parametro_codigo=codigo,
        tipo_resultado=tipo,
        valor=valor_str,
        valor_numerico=valor_num,
        operador=operador,
        unidad_original=unidad_original,
        unidad_normalizada=unidad_normalizada,
        ref_min=ref_min,
        ref_max=ref_max,
        ref_texto=ref_texto,
        laboratorio_origen=lab_origen,
        tipo_muestra=tipo_muestra,
        extraccion_en=extraccion_en,
        resultado_en=resultado_en,
        anormal_informado=anormal if isinstance(anormal, bool) else None,
        cs_ncs=cs_ncs,
        es_basal=es_basal,
        identidad=identidad,
        origen_id=origen_id,
        fuente=fuente,
        disponibilidad=disponibilidad,
        referencia_origen=referencia_origen,
        importado_en=importado_en,
    )

    if vigente is None:
        fila = ResultadoLaboratorio(centro_id=centro_id, **campos)
        session.add(fila)
        session.flush()
        return fila

    # ¿Cambio real?
    snap = _snapshot(vigente)
    nuevo_cmp = {k: campos[k] for k in snap if k != "importado_en"}
    viejo_cmp = {k: snap[k] for k in nuevo_cmp}
    # Normalizar fechas del snapshot string vs objetos para comparación
    for k in ("extraccion_en", "resultado_en"):
        if isinstance(nuevo_cmp.get(k), (datetime, date)):
            nuevo_cmp[k] = nuevo_cmp[k].isoformat()
    if viejo_cmp != nuevo_cmp:
        session.add(
            ResultadoLaboratorioRevision(
                centro_id=centro_id,
                resultado_id=vigente.id,
                origen_id=origen_id,
                snapshot=snap,
                importado_en=vigente.importado_en,
                reemplazado_en=_ahora(),
                reemplazado_por=actor_id,
            )
        )
        for k, v in campos.items():
            setattr(vigente, k, v)
        session.flush()
    return vigente


def incorporar_lote(
    session: Session,
    centro_id: int,
    items: list[dict],
    *,
    actor_id: int | None = None,
) -> dict:
    creados = 0
    actualizados = 0
    for item in items:
        antes = session.scalar(
            select(ResultadoLaboratorio.id).where(
                ResultadoLaboratorio.centro_id == centro_id,
                ResultadoLaboratorio.origen_id == str(item.get("origen_id") or ""),
            )
        )
        incorporar(session, centro_id, item, actor_id=actor_id)
        if antes is None:
            creados += 1
        else:
            actualizados += 1
    session.commit()
    return {"creados": creados, "actualizados": actualizados, "total": creados + actualizados}


def listar_resultados(
    session: Session,
    centro_id: int,
    *,
    protocolo: str = "",
    participante: str = "",
    parametro_codigo: str = "",
    fuentes: frozenset[str] | None = None,
) -> list[ResultadoLaboratorio]:
    q = select(ResultadoLaboratorio).where(ResultadoLaboratorio.centro_id == centro_id)
    if protocolo.strip():
        ident = resolver_protocolo(session, centro_id, protocolo)
        etiquetas = list(ident.aliases) or [ident.codigo_canonico]
        q = q.where(ResultadoLaboratorio.protocolo.in_(etiquetas))
    if participante.strip():
        q = q.where(ResultadoLaboratorio.participante == participante.strip())
    if parametro_codigo.strip():
        q = q.where(ResultadoLaboratorio.parametro_codigo == parametro_codigo.strip())
    if fuentes:
        q = q.where(ResultadoLaboratorio.fuente.in_(list(fuentes)))
    filas = list(session.scalars(q))
    filas.sort(key=lambda f: (
        f.resultado_en.toordinal() if f.resultado_en else 0,
        f.extraccion_en.timestamp() if f.extraccion_en else 0,
        f.id,
    ))
    return filas


def revisiones_de(session: Session, centro_id: int, resultado_id: int) -> dict | None:
    fila = session.get(ResultadoLaboratorio, resultado_id)
    if fila is None or fila.centro_id != centro_id:
        return None
    revs = list(
        session.scalars(
            select(ResultadoLaboratorioRevision)
            .where(
                ResultadoLaboratorioRevision.centro_id == centro_id,
                ResultadoLaboratorioRevision.resultado_id == resultado_id,
            )
            .order_by(ResultadoLaboratorioRevision.reemplazado_en.desc())
        )
    )
    return {
        "resultado": serializar(fila),
        "revisiones": [
            {
                "id": r.id,
                "origen_id": r.origen_id,
                "snapshot": r.snapshot,
                "importado_en": r.importado_en.isoformat() if r.importado_en else None,
                "reemplazado_en": r.reemplazado_en.isoformat() if r.reemplazado_en else None,
                "reemplazado_por": r.reemplazado_por,
            }
            for r in revs
        ],
    }


def _orden_clinico(fila: ResultadoLaboratorio) -> tuple:
    fecha = fila.resultado_en or (fila.extraccion_en.date() if fila.extraccion_en else None)
    return (
        fecha.toordinal() if fecha else 0,
        fila.extraccion_en.timestamp() if fila.extraccion_en else 0,
        fila.id,
    )


def _delta(a: float | None, b: float | None) -> dict:
    if a is None or b is None:
        return {"absoluto": None, "porcentual": None}
    abs_d = a - b
    pct = None if b == 0 else round(100.0 * abs_d / b, 2)
    return {"absoluto": round(abs_d, 4), "porcentual": pct}


def serie_parametro(
    session: Session,
    centro_id: int,
    participante: str,
    protocolo: str,
    parametro_codigo: str,
) -> dict:
    filas = listar_resultados(
        session, centro_id, protocolo=protocolo, participante=participante, parametro_codigo=parametro_codigo
    )
    filas_ok = [f for f in filas if f.disponibilidad != "nd"]
    filas_ok.sort(key=_orden_clinico)
    basal = next((f for f in filas_ok if f.es_basal), None)
    puntos = []
    anterior = None
    for f in filas_ok:
        pts = {
            "id": f.id,
            "visita": f.visita,
            "visita_origen": f.visita_origen,
            "fecha": (f.resultado_en or (f.extraccion_en.date() if f.extraccion_en else None)),
            "extraccion_en": f.extraccion_en.isoformat() if f.extraccion_en else None,
            "resultado_en": f.resultado_en.isoformat() if f.resultado_en else None,
            "valor": f.valor,
            "valor_numerico": f.valor_numerico,
            "operador": f.operador,
            "unidad_original": f.unidad_original,
            "unidad_normalizada": f.unidad_normalizada,
            "ref_min": f.ref_min,
            "ref_max": f.ref_max,
            "ref_texto": f.ref_texto,
            "laboratorio_origen": f.laboratorio_origen,
            "tipo_muestra": f.tipo_muestra,
            "anormal_informado": f.anormal_informado,
            "cs_ncs": f.cs_ncs,
            "es_basal": f.es_basal,
            "fuente": f.fuente,
            "delta_basal": _delta(f.valor_numerico, basal.valor_numerico if basal else None),
            "delta_anterior": _delta(f.valor_numerico, anterior.valor_numerico if anterior else None),
        }
        pts["fecha"] = pts["fecha"].isoformat() if pts["fecha"] else None
        puntos.append(pts)
        anterior = f

    ultimo = puntos[-1] if puntos else None
    return {
        "parametro_codigo": parametro_codigo,
        "etiqueta": etiqueta(parametro_codigo),
        "en_catalogo": parametro_codigo in analitos(),
        "basal": serializar(basal) if basal else None,
        "ultimo": ultimo,
        "puntos": puntos,
        "total": len(puntos),
        "nd_omitidos": len(filas) - len(filas_ok),
    }


def paciente_laboratorio(
    session: Session,
    centro_id: int,
    participante: str,
    protocolo: str,
    *,
    parametro: str | None = None,
) -> dict:
    """Sección Laboratorio para Paciente 360°. Incluye cualquier analito presente + prioritarios del catálogo."""
    filas = listar_resultados(session, centro_id, protocolo=protocolo, participante=participante)
    codigos_presentes = sorted({f.parametro_codigo for f in filas})
    prioritarios = [a["codigo"] for a in listar_analitos(priorizar=True)]
    # Unión: prioritarios primero, luego cualquier otro presente sin tocar código central.
    orden: list[str] = []
    for c in prioritarios:
        if c not in orden:
            orden.append(c)
    for c in codigos_presentes:
        if c not in orden:
            orden.append(c)

    tarjetas = []
    series: dict[str, dict] = {}
    for codigo in orden:
        serie = serie_parametro(session, centro_id, participante, protocolo, codigo)
        series[codigo] = serie
        if serie["total"] == 0 and codigo not in codigos_presentes:
            continue
        ultimo = serie.get("ultimo")
        basal = serie.get("basal")
        tarjetas.append({
            "id": codigo,
            "etiqueta": serie["etiqueta"],
            "en_catalogo": serie["en_catalogo"],
            "ultimo": {
                "valor": ultimo.get("valor") if ultimo else None,
                "valor_numerico": ultimo.get("valor_numerico") if ultimo else None,
                "unidad": (ultimo.get("unidad_normalizada") or ultimo.get("unidad_original")) if ultimo else None,
                "fecha": ultimo.get("fecha") if ultimo else None,
                "visita": ultimo.get("visita") if ultimo else None,
                "ref_min": ultimo.get("ref_min") if ultimo else None,
                "ref_max": ultimo.get("ref_max") if ultimo else None,
                "anormal_informado": ultimo.get("anormal_informado") if ultimo else None,
                "cs_ncs": ultimo.get("cs_ncs") if ultimo else None,
            } if ultimo else None,
            "basal": {
                "valor": basal.get("valor") if basal else None,
                "valor_numerico": basal.get("valor_numerico") if isinstance(basal, dict) else None,
                "unidad": (basal.get("unidad_normalizada") or basal.get("unidad_original")) if basal else None,
            } if basal else None,
            "delta_basal": ultimo.get("delta_basal") if ultimo else None,
            "delta_anterior": ultimo.get("delta_anterior") if ultimo else None,
            "puntos": len(serie["puntos"]),
        })

    seleccionado = parametro or (tarjetas[0]["id"] if tarjetas else (orden[0] if orden else None))
    historico = [serializar(f) for f in sorted(filas, key=_orden_clinico, reverse=True)]

    return {
        "protocolo": resolver_protocolo(session, centro_id, protocolo).codigo_canonico,
        "participante": participante,
        "catalogo": listar_analitos(priorizar=True),
        "parametros_disponibles": orden,
        "parametro_seleccionado": seleccionado,
        "tarjetas": tarjetas,
        "series": series,
        "serie_activa": series.get(seleccionado) if seleccionado else None,
        "historico": historico,
        "limitaciones": [
            "No se infieren valores, unidades, rangos ni clasificaciones CS/NCS.",
            "Un resultado ausente (ND) no se interpreta como normal.",
            "No hay conversión automática de unidades.",
            "Fuera de rango de referencia ≠ inconsistencia de datos de auditoría.",
            "Datos de Etapa 4A limitados a fuentes sintéticas QA (demo/test) en esta entrega.",
        ],
    }
