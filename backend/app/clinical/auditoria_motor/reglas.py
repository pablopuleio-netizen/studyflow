"""Evaluadores de las 12 familias de reglas (calidad de datos QA)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import MedicionHistorica, MedicionHistoricaRevision
from ..protocolo_identidad import dedupe_mediciones_lectura, etiquetas_equivalentes, resolver_protocolo
from .catalogo import parametros_efectivos
from .util import (
    candidato,
    dias_entre,
    fecha_de,
    mediciones_comparables,
    minuto,
    numero,
    orden_visita,
    posicion_norm,
    toma_norm,
    unidad_norm,
)

VARIABLES_SERIE = ("peso", "talla", "cintura", "pa_sistolica", "pa_diastolica", "fc")


def cargar_grupos_qa(
    session: Session,
    centro_id: int,
    fuentes: frozenset[str],
    protocolo: str = "",
    participante: str = "",
) -> dict[tuple[str, str, str], list[MedicionHistorica]]:
    consulta = select(MedicionHistorica).where(
        MedicionHistorica.centro_id == centro_id,
        MedicionHistorica.fuente.in_(list(fuentes)),
    )
    canon = None
    if protocolo.strip():
        etiquetas = etiquetas_equivalentes(session, centro_id, protocolo)
        consulta = consulta.where(MedicionHistorica.protocolo.in_(etiquetas))
        canon = resolver_protocolo(session, centro_id, protocolo).codigo_canonico
    if participante.strip():
        consulta = consulta.where(MedicionHistorica.participante == participante.strip())
    filas_raw = list(session.scalars(consulta))
    filas, _ = dedupe_mediciones_lectura(filas_raw, canon=canon)
    grupos: dict[tuple[str, str, str], list[MedicionHistorica]] = defaultdict(list)
    cache_proto: dict[str, str] = {}
    for fila in filas:
        bruto = str(fila.protocolo or "")
        if bruto not in cache_proto:
            cache_proto[bruto] = resolver_protocolo(session, centro_id, bruto).codigo_canonico
        grupos[(cache_proto[bruto], fila.participante, fila.visita_origen)].append(fila)
    return grupos


def _valor_variable(filas: list[MedicionHistorica], variable: str, *, toma: int | None = None, posicion: str | None = None) -> MedicionHistorica | None:
    cands = [f for f in filas if f.variable == variable and f.disponibilidad != "nd"]
    if toma is not None:
        cands = [f for f in cands if toma_norm(f.toma) == toma_norm(toma)]
    if posicion is not None:
        cands = [f for f in cands if posicion_norm(f.posicion) == posicion_norm(posicion)]
    return cands[0] if cands else None


def _delta_serie(
    session: Session,
    centro_id: int,
    codigo: str,
    categoria: str,
    variable: str,
    actual: list[MedicionHistorica],
    anterior: list[MedicionHistorica] | None,
    basal: MedicionHistorica | None,
    params_key_abs: str,
    params_key_pct: str | None,
    params_fn=None,
) -> dict | None:
    act = _valor_variable(actual, variable)
    if act is None:
        return None
    valor = numero(act.valor)
    if valor is None:
        return None
    ref_fila = None
    origen = None
    if anterior:
        for prev in anterior:
            if prev.variable == variable and mediciones_comparables(act, prev):
                ref_fila = prev
                origen = "anterior"
                break
    if ref_fila is None and basal is not None and mediciones_comparables(act, basal):
        ref_fila = basal
        origen = "basal"
    if ref_fila is None:
        return None
    ref = numero(ref_fila.valor)
    if ref is None or ref == 0:
        return None
    version, params, _etiq = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))(codigo, actual[0].protocolo)
    umbral_abs = float(params.get(params_key_abs) or params.get("delta_abs") or 0)
    umbral_pct = params.get(params_key_pct) if params_key_pct else params.get("delta_pct")
    delta = abs(valor - ref)
    pct = (delta / abs(ref)) * 100
    ok_abs = umbral_abs and delta >= umbral_abs
    ok_pct = umbral_pct is not None and pct >= float(umbral_pct)
    if not ok_abs and not ok_pct:
        return None
    dias = dias_entre(fecha_de(anterior) if anterior else (basal.fecha_clinica or basal.fecha if basal else None), fecha_de(actual))
    muestra = actual[0]
    return candidato(
        regla=codigo,
        version=version,
        categoria=categoria,
        protocolo=resolver_protocolo(session, centro_id, muestra.protocolo).codigo_canonico,
        participante=muestra.participante,
        visita=muestra.visita,
        visita_origen=muestra.visita_origen,
        fecha_clinica=fecha_de(actual),
        motivo=f"Variación de {variable}: Δ {round(delta, 2)} ({round(pct, 1)}%) vs {origen} (umbrales orientativos QA).",
        valores={
            "variable": variable,
            "actual": valor,
            "referencia": ref,
            "origen_referencia": origen,
            "delta_abs": round(delta, 2),
            "delta_pct": round(pct, 1),
            "unidad": act.unidad_canonica or act.unidad or params.get("unidad"),
            "dias_entre": dias,
            "posicion": act.posicion,
            "toma": toma_norm(act.toma),
            "es_basal_ref": bool(origen == "basal"),
        },
        evidencia={
            "medicion_id_actual": act.id,
            "medicion_id_ref": ref_fila.id,
            "umbrales": {"delta_abs": umbral_abs, "delta_pct": umbral_pct},
            "etiqueta": "umbrales orientativos QA — no requisitos clínicos",
        },
        clave_identidad=f"{variable}|{origen}|{ref_fila.visita_origen}",
        fuente_datos=act.fuente,
    )


def evaluar_todas(
    session: Session,
    centro_id: int,
    *,
    fuentes: frozenset[str],
    protocolo: str = "",
    participante: str = "",
) -> list[dict]:
    from .catalogo import asegurar_catalogo

    asegurar_catalogo(session)
    # Cache de parámetros por (codigo, protocolo) para no golpear DB por visita.
    cache_params: dict[tuple[str, str], tuple[int, dict, str]] = {}

    def params(codigo: str, proto: str) -> tuple[int, dict, str]:
        key = (codigo, proto or "")
        if key not in cache_params:
            cache_params[key] = parametros_efectivos(session, codigo, centro_id, proto, asegurar=False)
        return cache_params[key]

    grupos = cargar_grupos_qa(session, centro_id, fuentes, protocolo, participante)
    por_persona: dict[tuple[str, str], list[tuple[tuple, list[MedicionHistorica]]]] = defaultdict(list)
    for (prot, part, _vo), filas in grupos.items():
        por_persona[(prot, part)].append((orden_visita(filas), filas))

    # Precargar revisiones solo para IDs del lote (cambio histórico).
    ids = [f.id for filas in grupos.values() for f in filas]
    revs_por_med: dict[int, list[MedicionHistoricaRevision]] = defaultdict(list)
    if ids:
        for rev in session.scalars(
            select(MedicionHistoricaRevision).where(MedicionHistoricaRevision.medicion_id.in_(ids))
        ):
            revs_por_med[rev.medicion_id].append(rev)

    salida: list[dict] = []
    for (prot, part), visitas in por_persona.items():
        visitas.sort(key=lambda item: item[0])
        basal_por_var: dict[str, MedicionHistorica] = {}
        anterior_filas: list[MedicionHistorica] | None = None
        for _ord, filas in visitas:
            for f in filas:
                if f.es_basal and f.variable in VARIABLES_SERIE:
                    basal_por_var[f.variable] = f

            for cand in (
                _delta_serie(session, centro_id, "clin.peso_delta", "antropometria", "peso", filas, anterior_filas, basal_por_var.get("peso"), "delta_abs", "delta_pct", params),
                _delta_serie(session, centro_id, "clin.talla_delta", "antropometria", "talla", filas, anterior_filas, basal_por_var.get("talla"), "delta_abs", None, params),
                _delta_serie(session, centro_id, "clin.cintura_delta", "antropometria", "cintura", filas, anterior_filas, basal_por_var.get("cintura"), "delta_abs", None, params),
                _regla_pa_variacion(session, centro_id, filas, anterior_filas, params),
                *_regla_pa_incompatible(session, centro_id, filas, params),
                *_regla_fc_inusual(session, centro_id, filas, params),
                *_regla_unidad(session, centro_id, filas, params),
                *_regla_duplicada(session, centro_id, filas, params),
                _regla_repeticion(session, centro_id, filas, anterior_filas, params),
                *_regla_discrepancia_fuentes(session, centro_id, filas, fuentes, params),
                *_regla_horario(session, centro_id, filas, params),
                *_regla_cambio_historico(session, centro_id, filas, params, revs_por_med),
                *_regla_faltante_esperado(session, centro_id, filas, params),
            ):
                if cand:
                    cand["protocolo"] = prot
                    salida.append(cand)
            anterior_filas = filas

    # Etapa 4A: calidad de datos de laboratorio (fuentes QA únicamente).
    from .reglas_lab import evaluar_laboratorio

    salida.extend(
        evaluar_laboratorio(
            session,
            centro_id,
            fuentes=fuentes,
            protocolo=protocolo,
            participante=participante,
        )
    )
    return salida


def _regla_pa_variacion(session, centro_id, actual, anterior, params_fn=None) -> dict | None:
    if not anterior:
        return None
    version, params, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.pa_variacion", actual[0].protocolo)
    for var, key in (("pa_sistolica", "delta_pas"), ("pa_diastolica", "delta_pad")):
        act = _valor_variable(actual, var)
        if act is None:
            continue
        for prev in anterior:
            if prev.variable != var or not mediciones_comparables(act, prev):
                continue
            if toma_norm(act.toma) != toma_norm(prev.toma):
                continue
            va, vb = numero(act.valor), numero(prev.valor)
            if va is None or vb is None:
                continue
            delta = abs(va - vb)
            umbral = float(params.get(key) or 0)
            if delta < umbral:
                continue
            dias = dias_entre(fecha_de(anterior), fecha_de(actual))
            return candidato(
                regla="clin.pa_variacion",
                version=version,
                categoria="signos_vitales",
                protocolo=actual[0].protocolo,
                participante=actual[0].participante,
                visita=actual[0].visita,
                visita_origen=actual[0].visita_origen,
                fecha_clinica=fecha_de(actual),
                motivo=f"Variación de {var}: Δ {round(delta, 1)} mmHg (umbral orientativo {umbral}).",
                valores={
                    "variable": var,
                    "actual": va,
                    "referencia": vb,
                    "delta_abs": round(delta, 1),
                    "delta_pct": round(abs(va - vb) / abs(vb) * 100, 1) if vb else None,
                    "dias_entre": dias,
                    "toma": toma_norm(act.toma),
                    "posicion": act.posicion,
                },
                evidencia={"umbrales": params, "medicion_id_actual": act.id, "medicion_id_ref": prev.id},
                clave_identidad=f"{var}|toma{toma_norm(act.toma)}|{prev.visita_origen}",
                fuente_datos=act.fuente,
            )
    return None


def _regla_pa_incompatible(session, centro_id, filas, params_fn=None) -> list[dict]:
    version, params, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.pa_incompatible", filas[0].protocolo)
    out = []
    por_toma: dict[int, dict] = defaultdict(dict)
    for f in filas:
        if f.variable in {"pa_sistolica", "pa_diastolica"}:
            por_toma[toma_norm(f.toma)][f.variable] = f
    for toma, vars_ in por_toma.items():
        pas_f, pad_f = vars_.get("pa_sistolica"), vars_.get("pa_diastolica")
        if not pas_f or not pad_f:
            continue
        if pas_f.posicion and pad_f.posicion and posicion_norm(pas_f.posicion) != posicion_norm(pad_f.posicion):
            continue
        pas, pad = numero(pas_f.valor), numero(pad_f.valor)
        if pas is None or pad is None:
            continue
        if pas > pad:
            continue
        out.append(
            candidato(
                regla="clin.pa_incompatible",
                version=version,
                categoria="signos_vitales",
                protocolo=filas[0].protocolo,
                participante=filas[0].participante,
                visita=filas[0].visita,
                visita_origen=filas[0].visita_origen,
                fecha_clinica=fecha_de(filas),
                motivo=f"PA incompatible: PAS {pas} ≤ PAD {pad} (toma {toma}).",
                valores={"pas": pas, "pad": pad, "toma": toma, "posicion": pas_f.posicion},
                evidencia={"parametros": params, "ids": [pas_f.id, pad_f.id]},
                clave_identidad=f"toma{toma}",
                fuente_datos=pas_f.fuente,
            )
        )
    return out


def _regla_fc_inusual(session, centro_id, filas, params_fn=None) -> list[dict]:
    version, params, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.fc_inusual", filas[0].protocolo)
    lo, hi = float(params.get("min_lpm") or 40), float(params.get("max_lpm") or 130)
    out = []
    for f in filas:
        if f.variable != "fc":
            continue
        v = numero(f.valor)
        if v is None:
            continue
        if lo <= v <= hi:
            continue
        out.append(
            candidato(
                regla="clin.fc_inusual",
                version=version,
                categoria="signos_vitales",
                protocolo=filas[0].protocolo,
                participante=filas[0].participante,
                visita=filas[0].visita,
                visita_origen=filas[0].visita_origen,
                fecha_clinica=fecha_de(filas),
                motivo=f"FC {v} lpm fuera de rango orientativo [{lo}, {hi}].",
                valores={"fc": v, "toma": toma_norm(f.toma), "posicion": f.posicion, "min": lo, "max": hi},
                evidencia={"medicion_id": f.id, "umbrales": params},
                clave_identidad=f"toma{toma_norm(f.toma)}|{f.id}",
                fuente_datos=f.fuente,
            )
        )
    return out


def _regla_unidad(session, centro_id, filas, params_fn=None) -> list[dict]:
    from .util import UNIDADES_OK

    version, params, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.unidad_inconsistente", filas[0].protocolo)
    out = []
    for f in filas:
        esperadas = UNIDADES_OK.get(f.variable)
        if not esperadas:
            continue
        u = unidad_norm(f.unidad or f.unidad_original)
        uc = unidad_norm(f.unidad_canonica)
        if not u and not uc:
            continue
        if u and u not in esperadas and (not uc or uc not in esperadas):
            out.append(
                candidato(
                    regla="clin.unidad_inconsistente",
                    version=version,
                    categoria="unidades",
                    protocolo=filas[0].protocolo,
                    participante=filas[0].participante,
                    visita=filas[0].visita,
                    visita_origen=filas[0].visita_origen,
                    fecha_clinica=fecha_de(filas),
                    motivo=f"Unidad '{f.unidad}' inconsistente para {f.variable} (canónica {f.unidad_canonica}).",
                    valores={"variable": f.variable, "unidad": f.unidad, "unidad_canonica": f.unidad_canonica, "valor": f.valor},
                    evidencia={"medicion_id": f.id, "esperadas": sorted(esperadas), "parametros": params},
                    clave_identidad=f"{f.variable}|{f.id}",
                    fuente_datos=f.fuente,
                )
            )
    return out


def _regla_duplicada(session, centro_id, filas, params_fn=None) -> list[dict]:
    """Duplicados no conciliados: misma clave lógica con valores distintos vigentes."""
    version, _, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.medicion_duplicada", filas[0].protocolo)
    # Sobre el grupo ya cargado (evita N+1). Dedupe de lectura puede ocultar conflictos:
    # reconsultar solo si hay sospecha de >1 fila misma variable.
    crudas = filas
    buckets: dict[tuple, list[MedicionHistorica]] = defaultdict(list)
    for f in crudas:
        key = (f.variable, toma_norm(f.toma), posicion_norm(f.posicion), f.fuente)
        buckets[key].append(f)
    out = []
    for key, items in buckets.items():
        if len(items) < 2:
            continue
        valores = {str(i.valor) for i in items}
        if len(valores) <= 1:
            # Idénticos: no conflicto nuevo (conciliable / no alerta de conflicto).
            continue
        out.append(
            candidato(
                regla="clin.medicion_duplicada",
                version=version,
                categoria="duplicidad",
                protocolo=filas[0].protocolo,
                participante=filas[0].participante,
                visita=filas[0].visita,
                visita_origen=filas[0].visita_origen,
                fecha_clinica=fecha_de(filas),
                motivo=f"Mediciones duplicadas no conciliadas para {key[0]} (valores {sorted(valores)}).",
                valores={"variable": key[0], "toma": key[1], "posicion": key[2], "valores": sorted(valores)},
                evidencia={"ids": [i.id for i in items], "origen_ids": [i.origen_id for i in items]},
                clave_identidad=f"{key[0]}|{key[1]}|{key[2]}|{key[3]}",
                fuente_datos=items[0].fuente,
            )
        )
    return out


def _regla_repeticion(session, centro_id, actual, anterior, params_fn=None) -> dict | None:
    if not anterior:
        return None
    version, params, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.repeticion_multiparametro", actual[0].protocolo)
    min_n = int(params.get("min_parametros") or 4)
    iguales = []
    for var in VARIABLES_SERIE:
        a = _valor_variable(actual, var)
        if a is None:
            continue
        for b in anterior:
            if b.variable != var or not mediciones_comparables(a, b):
                continue
            if str(a.valor) == str(b.valor) and numero(a.valor) is not None:
                iguales.append(var)
                break
    # parámetros independientes únicos
    unicos = sorted(set(iguales))
    if len(unicos) < min_n:
        return None
    dias = dias_entre(fecha_de(anterior), fecha_de(actual))
    return candidato(
        regla="clin.repeticion_multiparametro",
        version=version,
        categoria="duplicidad",
        protocolo=actual[0].protocolo,
        participante=actual[0].participante,
        visita=actual[0].visita,
        visita_origen=actual[0].visita_origen,
        fecha_clinica=fecha_de(actual),
        motivo=f"Repetición exacta de {len(unicos)} parámetros entre visitas ({', '.join(unicos)}).",
        valores={"parametros": unicos, "n": len(unicos), "dias_entre": dias, "visita_anterior": anterior[0].visita},
        evidencia={"min_parametros": min_n, "visita_origen_anterior": anterior[0].visita_origen},
        clave_identidad=f"vs|{anterior[0].visita_origen}",
        fuente_datos=actual[0].fuente,
    )


def _regla_discrepancia_fuentes(session, centro_id, filas, fuentes_permitidas, params_fn=None) -> list[dict]:
    """Solo si hay identidad de visita común y fuentes distintas con valores distintos.
    No trata DEMO vs TEST del mismo participante como fuentes del mismo paciente salvo fixture
    con seccion='fuente_comparable' y mismo visita_origen.
    """
    version, _, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.discrepancia_fuentes", filas[0].protocolo)
    marcadas = [f for f in filas if (f.seccion or "") == "fuente_comparable"]
    if not marcadas:
        return []
    crudas = [f for f in filas if (f.seccion or "") == "fuente_comparable" and f.fuente in fuentes_permitidas]
    por_clave: dict[tuple, list[MedicionHistorica]] = defaultdict(list)
    for f in crudas:
        por_clave[(f.variable, toma_norm(f.toma), posicion_norm(f.posicion))].append(f)
    out = []
    for clave, items in por_clave.items():
        fuentes = {i.fuente for i in items}
        if len(fuentes) < 2:
            continue
        vals = {str(i.valor) for i in items}
        if len(vals) <= 1:
            continue
        out.append(
            candidato(
                regla="clin.discrepancia_fuentes",
                version=version,
                categoria="transcripcion",
                protocolo=filas[0].protocolo,
                participante=filas[0].participante,
                visita=filas[0].visita,
                visita_origen=filas[0].visita_origen,
                fecha_clinica=fecha_de(filas),
                motivo=f"Discrepancia entre fuentes {sorted(fuentes)} en {clave[0]}: {sorted(vals)}.",
                valores={"variable": clave[0], "toma": clave[1], "por_fuente": {i.fuente: i.valor for i in items}},
                evidencia={"ids": [i.id for i in items], "nota": "fixture con identidad de visita confirmada"},
                clave_identidad=f"{clave[0]}|{clave[1]}|{clave[2]}",
                fuente_datos="demo",
            )
        )
    return out


def _regla_horario(session, centro_id, filas, params_fn=None) -> list[dict]:
    version, _, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.horario_inconsistente", filas[0].protocolo)
    fci = [f for f in filas if f.variable == "consentimiento_inicio" and minuto(f.hora or f.valor) is not None]
    vitales = [f for f in filas if f.variable in {"pa_sistolica", "pa_diastolica", "fc"} and minuto(f.hora) is not None]
    if not fci or not vitales:
        return []
    inicio = min(minuto(f.hora or f.valor) for f in fci)
    previos = [f for f in vitales if minuto(f.hora) < inicio]
    if not previos:
        return []
    return [
        candidato(
            regla="clin.horario_inconsistente",
            version=version,
            categoria="horarios",
            protocolo=filas[0].protocolo,
            participante=filas[0].participante,
            visita=filas[0].visita,
            visita_origen=filas[0].visita_origen,
            fecha_clinica=fecha_de(filas),
            motivo="Signos vitales con hora anterior al inicio de FCI (cuando ambas horas constan).",
            valores={
                "fci_inicio": min((f.hora or f.valor) for f in fci),
                "horas_vitales": sorted({f.hora for f in previos if f.hora}),
                "variables": sorted({f.variable for f in previos}),
            },
            evidencia={"ids_vitales": [f.id for f in previos], "ids_fci": [f.id for f in fci]},
            clave_identidad="fci_vs_vitales",
            fuente_datos=filas[0].fuente,
        )
    ]


def _regla_cambio_historico(session, centro_id, filas, params_fn=None, revs_por_med=None) -> list[dict]:
    """Solo si la magnitud del cambio supera umbral de la variable — no el mero hecho de editar."""
    version, params, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.cambio_historico", filas[0].protocolo)
    out = []
    umbrales_var = {
        "peso": (5.0, 5.0),
        "talla": (2.0, None),
        "cintura": (8.0, None),
        "pa_sistolica": (30.0, None),
        "pa_diastolica": (20.0, None),
        "fc": (20.0, None),
    }
    revs_por_med = revs_por_med or {}
    for f in filas:
        if f.variable not in umbrales_var:
            continue
        revs = sorted(revs_por_med.get(f.id) or [], key=lambda r: r.reemplazado_en or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        if not revs:
            continue
        prev = revs[0]
        va, vb = numero(f.valor), numero(prev.valor)
        if va is None or vb is None:
            continue
        delta = abs(va - vb)
        umbral_abs, umbral_pct = umbrales_var[f.variable]
        pct = (delta / abs(vb) * 100) if vb else 0
        if delta < umbral_abs and (umbral_pct is None or pct < umbral_pct):
            continue
        out.append(
            candidato(
                regla="clin.cambio_historico",
                version=version,
                categoria="historial",
                protocolo=filas[0].protocolo,
                participante=filas[0].participante,
                visita=filas[0].visita,
                visita_origen=filas[0].visita_origen,
                fecha_clinica=fecha_de(filas),
                motivo=f"Cambio histórico de {f.variable}: {vb} → {va} (Δ {round(delta, 2)}); requiere revisión de magnitud.",
                valores={
                    "variable": f.variable,
                    "actual": va,
                    "anterior": vb,
                    "delta_abs": round(delta, 2),
                    "delta_pct": round(pct, 1),
                    "toma": toma_norm(f.toma),
                },
                evidencia={"medicion_id": f.id, "revision_id": prev.id, "parametros": params},
                clave_identidad=f"{f.variable}|{f.id}|rev{prev.id}",
                fuente_datos=f.fuente,
            )
        )
    return out


def _regla_faltante_esperado(session, centro_id, filas, params_fn=None) -> list[dict]:
    """Solo variable 'expectativa' explícita (valor = nombre de variable esperada)."""
    version, _, _ = (params_fn or (lambda c, p: parametros_efectivos(session, c, centro_id, p)))("clin.dato_faltante_esperado", filas[0].protocolo)
    out = []
    expectativas = [f for f in filas if f.variable == "expectativa"]
    for exp in expectativas:
        var = str(exp.valor or "").strip()
        if not var:
            continue
        presente = _valor_variable(filas, var, toma=exp.toma)
        if presente is not None:
            continue
        out.append(
            candidato(
                regla="clin.dato_faltante_esperado",
                version=version,
                categoria="completitud",
                protocolo=filas[0].protocolo,
                participante=filas[0].participante,
                visita=filas[0].visita,
                visita_origen=filas[0].visita_origen,
                fecha_clinica=fecha_de(filas),
                motivo=f"Falta {var} con evidencia explícita de expectativa (toma {toma_norm(exp.toma)}).",
                valores={"variable_esperada": var, "toma": toma_norm(exp.toma)},
                evidencia={"expectativa_id": exp.id, "referencia": exp.referencia_alpha},
                clave_identidad=f"exp|{var}|toma{toma_norm(exp.toma)}",
                fuente_datos=exp.fuente,
            )
        )
    return out
