"""Reglas de calidad de datos de laboratorio (Etapa 4A).

Solo inconsistencias de datos. No generan diagnósticos, retests ni interrupciones de IP.
Fuera de rango de referencia ≠ inconsistencia (no se emite hallazgo solo por fuera de rango).
"""

from __future__ import annotations

import hashlib
from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..laboratorio_catalogo import umbral_cambio, unidad_compatible
from ..models import ResultadoLaboratorio
from ..protocolo_identidad import resolver_protocolo
from .catalogo import parametros_efectivos
from .util import huella, numero

FUENTES_QA = frozenset({"demo", "test"})


def _fecha_clinica(fila: ResultadoLaboratorio) -> date | None:
    if fila.resultado_en:
        return fila.resultado_en
    if fila.extraccion_en:
        return fila.extraccion_en.date()
    return None


def _identidad_hallazgo(codigo: str, fila: ResultadoLaboratorio, extra: str = "") -> str:
    bruto = f"{codigo}:{fila.protocolo}:{fila.participante}:{fila.visita_origen}:{fila.parametro_codigo}:{fila.origen_id}:{extra}"
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:48]


def _candidato(
    fila: ResultadoLaboratorio,
    codigo: str,
    version: int,
    motivo: str,
    valores: dict,
    evidencia: dict,
    *,
    extra_id: str = "",
) -> dict:
    evidencia_full = {**evidencia, "tipo": "inconsistencia_datos"}
    return {
        "identidad": _identidad_hallazgo(codigo, fila, extra_id),
        "regla_codigo": codigo,
        "regla_version": version,
        "categoria": "laboratorio",
        "protocolo": fila.protocolo,
        "participante": fila.participante,
        "visita": fila.visita,
        "visita_origen": fila.visita_origen,
        "fecha_clinica": _fecha_clinica(fila),
        "huella_evidencia": huella({"valores": valores, "evidencia": evidencia_full}),
        "motivo": motivo,
        "valores": valores,
        "evidencia": evidencia_full,
        "fuente_datos": fila.fuente,
    }


def _cargar(
    session: Session,
    centro_id: int,
    fuentes: frozenset[str],
    protocolo: str = "",
    participante: str = "",
) -> list[ResultadoLaboratorio]:
    q = select(ResultadoLaboratorio).where(
        ResultadoLaboratorio.centro_id == centro_id,
        ResultadoLaboratorio.fuente.in_(list(fuentes)),
    )
    if protocolo.strip():
        ident = resolver_protocolo(session, centro_id, protocolo)
        etiquetas = list(ident.aliases) or [ident.codigo_canonico]
        q = q.where(ResultadoLaboratorio.protocolo.in_(etiquetas))
    if participante.strip():
        q = q.where(ResultadoLaboratorio.participante == participante.strip())
    return list(session.scalars(q))


def evaluar_laboratorio(
    session: Session,
    centro_id: int,
    *,
    fuentes: frozenset[str] = FUENTES_QA,
    protocolo: str = "",
    participante: str = "",
) -> list[dict]:
    filas = _cargar(session, centro_id, fuentes, protocolo, participante)
    if not filas:
        return []

    cache_params: dict[tuple[str, str], tuple[int, dict, str]] = {}

    def params(codigo: str, proto: str) -> tuple[int, dict, str]:
        key = (codigo, proto or "")
        if key not in cache_params:
            cache_params[key] = parametros_efectivos(session, codigo, centro_id, proto, asegurar=False)
        return cache_params[key]

    salida: list[dict] = []
    salida.extend(_unidades(filas, params))
    salida.extend(_duplicados(filas, params))
    salida.extend(_contradictorios(filas, params))
    salida.extend(_fechas(filas, params))
    salida.extend(_rangos(filas, params))
    salida.extend(_cambios(filas, params))
    return salida


def _unidades(filas, params_fn) -> list[dict]:
    out = []
    for f in filas:
        if f.disponibilidad == "nd":
            continue
        version, _p, _ = params_fn("lab.unidad_incompatible", f.protocolo)
        ok = unidad_compatible(f.parametro_codigo, f.unidad_original or f.unidad_normalizada)
        if ok is False:
            out.append(_candidato(
                f, "lab.unidad_incompatible", version,
                f"Unidad incompatible para {f.parametro_codigo}: {f.unidad_original or 'ausente'}.",
                {
                    "parametro_codigo": f.parametro_codigo,
                    "unidad_original": f.unidad_original,
                    "unidad_normalizada": f.unidad_normalizada,
                    "valor": f.valor,
                },
                {"resultado_id": f.id, "origen_id": f.origen_id},
            ))
    return out


def _duplicados(filas, params_fn) -> list[dict]:
    out = []
    por_id: dict[str, list[ResultadoLaboratorio]] = defaultdict(list)
    for f in filas:
        por_id[f.identidad].append(f)
    for identidad, grupo in por_id.items():
        if len(grupo) < 2:
            continue
        origenes = {g.origen_id for g in grupo}
        if len(origenes) < 2:
            continue
        f = grupo[0]
        version, _p, _ = params_fn("lab.duplicado", f.protocolo)
        out.append(_candidato(
            f, "lab.duplicado", version,
            f"Duplicados no conciliados para {f.parametro_codigo} (identidad {identidad[:12]}…).",
            {
                "parametro_codigo": f.parametro_codigo,
                "identidad": identidad,
                "origenes": sorted(origenes),
                "valores": [g.valor for g in grupo],
            },
            {"resultado_ids": [g.id for g in grupo]},
            extra_id=identidad,
        ))
    return out


def _contradictorios(filas, params_fn) -> list[dict]:
    out = []
    grupos: dict[tuple, list[ResultadoLaboratorio]] = defaultdict(list)
    for f in filas:
        if f.disponibilidad == "nd":
            continue
        clave = (
            f.protocolo,
            f.participante,
            f.visita_origen,
            f.parametro_codigo,
            f.extraccion_en.isoformat() if f.extraccion_en else "",
            f.laboratorio_origen or "",
        )
        grupos[clave].append(f)
    for clave, grupo in grupos.items():
        if len(grupo) < 2:
            continue
        valores = {(g.valor, g.operador or "", g.unidad_original or "") for g in grupo}
        if len(valores) < 2:
            continue
        f = grupo[0]
        version, _p, _ = params_fn("lab.resultado_contradictorio", f.protocolo)
        out.append(_candidato(
            f, "lab.resultado_contradictorio", version,
            f"Resultados contradictorios para {f.parametro_codigo} en la misma determinación.",
            {
                "parametro_codigo": f.parametro_codigo,
                "valores": sorted({g.valor for g in grupo}),
                "unidades": sorted({g.unidad_original or "" for g in grupo}),
            },
            {"resultado_ids": [g.id for g in grupo], "clave": list(clave)},
            extra_id="|".join(str(x) for x in clave),
        ))
    return out


def _fechas(filas, params_fn) -> list[dict]:
    out = []
    for f in filas:
        version, _p, _ = params_fn("lab.fecha_inconsistente", f.protocolo)
        problemas = []
        if f.extraccion_en and f.resultado_en and f.resultado_en < f.extraccion_en.date():
            problemas.append("resultado_en anterior a extraccion_en")
        if f.extraccion_en and f.importado_en and f.extraccion_en.date() > f.importado_en.date():
            problemas.append("extraccion_en posterior a importado_en")
        if not problemas:
            continue
        out.append(_candidato(
            f, "lab.fecha_inconsistente", version,
            f"Inconsistencia de fechas: {'; '.join(problemas)}.",
            {
                "extraccion_en": f.extraccion_en.isoformat() if f.extraccion_en else None,
                "resultado_en": f.resultado_en.isoformat() if f.resultado_en else None,
                "importado_en": f.importado_en.isoformat() if f.importado_en else None,
                "problemas": problemas,
            },
            {"resultado_id": f.id, "origen_id": f.origen_id},
        ))
    return out


def _rangos(filas, params_fn) -> list[dict]:
    out = []
    for f in filas:
        if f.ref_min is None or f.ref_max is None:
            continue
        if f.ref_min <= f.ref_max:
            continue
        version, _p, _ = params_fn("lab.rango_incoherente", f.protocolo)
        out.append(_candidato(
            f, "lab.rango_incoherente", version,
            f"Rango de referencia incoherente (min {f.ref_min} > max {f.ref_max}).",
            {
                "ref_min": f.ref_min,
                "ref_max": f.ref_max,
                "parametro_codigo": f.parametro_codigo,
                "valor": f.valor,
            },
            {
                "resultado_id": f.id,
                "origen_id": f.origen_id,
                "nota": "No implica juicio clínico sobre el valor.",
            },
        ))
    return out


def _cambios(filas, params_fn) -> list[dict]:
    out = []
    por_serie: dict[tuple, list[ResultadoLaboratorio]] = defaultdict(list)
    for f in filas:
        if f.disponibilidad == "nd" or f.valor_numerico is None:
            continue
        por_serie[(f.protocolo, f.participante, f.parametro_codigo)].append(f)

    for (proto, _part, codigo), grupo in por_serie.items():
        grupo.sort(key=lambda x: (
            (x.resultado_en or (x.extraccion_en.date() if x.extraccion_en else date.min)).toordinal(),
            x.id,
        ))
        version, params_db, _ = params_fn("lab.cambio_llamativo", proto)
        umbral_cat = umbral_cambio(codigo)
        delta_abs = numero(params_db.get("delta_abs")) if params_db.get("delta_abs") is not None else numero(umbral_cat.get("delta_abs"))
        delta_pct = numero(params_db.get("delta_pct")) if params_db.get("delta_pct") is not None else numero(umbral_cat.get("delta_pct"))
        por_analito = params_db.get("por_analito") if isinstance(params_db.get("por_analito"), dict) else None
        if por_analito and codigo in por_analito:
            delta_abs = numero(por_analito[codigo].get("delta_abs")) or delta_abs
            delta_pct = numero(por_analito[codigo].get("delta_pct")) or delta_pct

        anterior = None
        for f in grupo:
            if anterior is None:
                anterior = f
                continue
            u_a = (anterior.unidad_original or anterior.unidad_normalizada or "").casefold()
            u_b = (f.unidad_original or f.unidad_normalizada or "").casefold()
            if u_a and u_b and u_a != u_b:
                anterior = f
                continue
            va, vb = anterior.valor_numerico, f.valor_numerico
            if va is None or vb is None:
                anterior = f
                continue
            d_abs = abs(vb - va)
            d_pct = None if va == 0 else abs(100.0 * (vb - va) / va)
            dispara = False
            if delta_abs is not None and d_abs >= delta_abs:
                dispara = True
            if delta_pct is not None and d_pct is not None and d_pct >= delta_pct:
                dispara = True
            if dispara:
                out.append(_candidato(
                    f, "lab.cambio_llamativo", version,
                    f"Cambio llamativo de {codigo}: Δabs={round(d_abs, 4)} Δ%={None if d_pct is None else round(d_pct, 2)} (umbrales orientativos QA).",
                    {
                        "parametro_codigo": codigo,
                        "valor_anterior": anterior.valor,
                        "valor_actual": f.valor,
                        "delta_abs": round(d_abs, 4),
                        "delta_pct": None if d_pct is None else round(d_pct, 2),
                        "umbral_abs": delta_abs,
                        "umbral_pct": delta_pct,
                        "unidad": f.unidad_original,
                    },
                    {
                        "resultado_id": f.id,
                        "resultado_anterior_id": anterior.id,
                        "nota": "Orientativo de calidad de datos; no es criterio clínico ni de protocolo.",
                    },
                    extra_id=str(anterior.id),
                ))
            anterior = f
    return out
