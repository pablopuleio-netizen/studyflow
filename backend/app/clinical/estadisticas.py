"""Series de evolución y Paciente 360° a partir de medicion_historica."""

from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from .auditoria_clinica import hallazgos as hallazgos_clinicos
from .historico import cobertura, consultar, opciones
from .laboratorio_resultados import paciente_laboratorio
from .models import MedicionHistorica
from .fuente_datos import filtro_fuentes_clinicas
from .protocolo_identidad import (
    dedupe_mediciones_lectura,
    resolver_protocolo,
)

VARIABLES_SERIE = (
    "peso",
    "talla",
    "cintura",
    "pa_sistolica",
    "pa_diastolica",
    "fc",
    "consentimiento_inicio",
    "eventos_adversos",
)

TARJETAS_360 = (
    {"id": "peso", "variable": "peso", "etiqueta": "Peso", "unidad": "kg", "pct": True},
    {"id": "pa_sistolica", "variable": "pa_sistolica", "etiqueta": "PAS", "unidad": "mmHg", "pct": True},
    {"id": "pa_diastolica", "variable": "pa_diastolica", "etiqueta": "PAD", "unidad": "mmHg", "pct": True},
    {"id": "fc", "variable": "fc", "etiqueta": "FC", "unidad": "lpm", "pct": True},
    {"id": "cintura", "variable": "cintura", "etiqueta": "Cintura", "unidad": "cm", "pct": True},
    {"id": "imc", "variable": "imc", "etiqueta": "IMC", "unidad": "kg/m²", "pct": True, "derivado": True},
)

# Hallazgos excluidos de la ficha 360 hasta disponer de datos de cierre.
HALLAZGOS_EXCLUIDOS_360 = frozenset()  # ea_sin_cierre retirado del motor (Etapa 3)


def _numero(valor) -> float | None:
    try:
        return float(str(valor or "").replace(",", "."))
    except ValueError:
        return None


def _nombres_screening() -> tuple[dict[str, str], dict[str, set[str]]]:
    """Best-effort: mapa id→nombre (único) e índice nombre→ids para búsqueda."""
    por_id: dict[str, str] = {}
    por_nombre: dict[str, set[str]] = defaultdict(set)
    try:
        from . import screening

        copia = screening.leer()
    except Exception:
        return {}, {}
    candidatos: dict[str, list[str]] = defaultdict(list)
    for fila in copia.get("filas") or []:
        part = str(fila.get("participante") or "").strip()
        nombre = str(fila.get("nombre") or "").strip()
        if not part or not nombre:
            continue
        candidatos[part.casefold()].append(nombre)
        por_nombre[nombre.casefold()].add(part)
    for clave, nombres in candidatos.items():
        unicos = list(dict.fromkeys(nombres))
        if len(unicos) == 1:
            por_id[clave] = unicos[0]
    return por_id, por_nombre


def _protocolos_participante(
    session: Session,
    centro_id: int,
    participante: str,
    *,
    incluir_no_clinicos: bool = True,
) -> list[str]:
    fuentes_ok = filtro_fuentes_clinicas(incluir_no_clinicos)
    consulta = select(MedicionHistorica).where(
        MedicionHistorica.centro_id == centro_id,
        MedicionHistorica.participante == participante,
    )
    if not incluir_no_clinicos:
        consulta = consulta.where(MedicionHistorica.fuente.in_(list(fuentes_ok)))
    filas = list(session.scalars(consulta))
    canonicos: dict[str, str] = {}
    for fila in filas:
        canon = resolver_protocolo(session, centro_id, fila.protocolo).codigo_canonico
        fecha = (fila.fecha_clinica or fila.fecha)
        clave = fecha.isoformat() if fecha else ""
        prev = canonicos.get(canon)
        if prev is None or clave >= prev:
            canonicos[canon] = clave
    return sorted(canonicos.keys(), key=lambda c: canonicos[c], reverse=True)


def series(session: Session, centro_id: int, participante: str, protocolo: str) -> dict:
    historico = consultar(session, centro_id, participante, protocolo)
    visitas_out = []
    ea_si = 0
    tomas_pa = 0
    fci = 0
    for visita in historico["visitas"]:
        por_var: dict[str, list[dict]] = {var: [] for var in VARIABLES_SERIE}
        for item in visita.get("mediciones") or []:
            variable = item.get("variable")
            if variable not in por_var:
                continue
            por_var[variable].append({
                "toma": item.get("toma"),
                "valor": item.get("valor"),
                "unidad": item.get("unidad"),
                "hora": item.get("hora"),
                "posicion": item.get("posicion"),
                "anterior": item.get("anterior"),
                "basal": item.get("basal"),
                "disponibilidad": item.get("disponibilidad"),
                "referencia_alpha": item.get("referencia_alpha"),
            })
            if variable in {"pa_sistolica", "pa_diastolica"}:
                tomas_pa += 1
            if variable == "consentimiento_inicio":
                fci += 1
            if variable == "eventos_adversos" and str(item.get("valor") or "").lower() in {"si", "sí"}:
                ea_si += 1
        visitas_out.append({
            "visita": visita["visita"],
            "visita_id": visita["visita_id"],
            "fecha": visita.get("fecha"),
            "basal": visita.get("basal"),
            "captura": visita.get("captura"),
            "series": {var: valores for var, valores in por_var.items() if valores},
        })
    return {
        "participante": participante,
        "protocolo": protocolo,
        "resumen": {
            "visitas": len(visitas_out),
            "visitas_con_ea": ea_si,
            "tomas_pa": tomas_pa,
            "fci_registrados": fci,
        },
        "visitas": visitas_out,
    }


def listar_opciones(session: Session, centro_id: int, protocolo: str = "", *, incluir_no_clinicos: bool = False) -> dict:
    return opciones(session, centro_id, protocolo, incluir_no_clinicos=incluir_no_clinicos)


def _puntos_variable(historico: dict, variable: str) -> list[dict]:
    puntos = []
    for visita in historico.get("visitas") or []:
        for item in visita.get("mediciones") or []:
            if item.get("variable") != variable:
                continue
            disp = item.get("disponibilidad") or "si"
            if variable != "eventos_adversos" and disp == "nd":
                continue
            if variable not in {"eventos_adversos", "consentimiento_inicio"} and _numero(item.get("valor")) is None:
                continue
            puntos.append({
                "visita": visita.get("visita"),
                "visita_id": visita.get("visita_id"),
                "fecha": visita.get("fecha_clinica") or visita.get("fecha"),
                "valor": item.get("valor"),
                "unidad": item.get("unidad_canonica") or item.get("unidad"),
                "hora": item.get("hora"),
                "toma": item.get("toma"),
                "posicion": item.get("posicion"),
                "basal_visita": visita.get("basal") is True,
                "referencia_alpha": item.get("referencia_alpha"),
                "medicion_id": item.get("medicion_id"),
                "disponibilidad": disp,
            })
    puntos.sort(key=lambda p: (p.get("fecha") or "", p.get("visita_id") or "", p.get("toma") or 0))
    return puntos


def _tarjeta_desde_puntos(cfg: dict, puntos: list[dict]) -> dict | None:
    if not puntos:
        return None
    # Para PA: no promediar; último punto = última toma cronológica.
    ultimo = puntos[-1]
    valor_n = _numero(ultimo["valor"])
    basal_pts = [p for p in puntos if p.get("basal_visita")]
    if basal_pts:
        ref = basal_pts[0]
        ref_origen = "basal"
    else:
        ref = puntos[0]
        ref_origen = "primer_registro"
    ref_n = _numero(ref["valor"])
    delta = abs_delta = pct = None
    if valor_n is not None and ref_n is not None:
        delta = round(valor_n - ref_n, 2)
        abs_delta = round(abs(valor_n - ref_n), 2)
        if ref_n != 0 and cfg.get("pct"):
            pct = round(((valor_n - ref_n) / abs(ref_n)) * 100, 1)
    return {
        "id": cfg["id"],
        "etiqueta": cfg["etiqueta"],
        "variable": cfg["variable"],
        "unidad": ultimo.get("unidad") or cfg.get("unidad"),
        "ultimo": {
            "valor": ultimo["valor"],
            "fecha": ultimo.get("fecha"),
            "visita": ultimo.get("visita"),
            "toma": ultimo.get("toma"),
            "posicion": ultimo.get("posicion"),
            "hora": ultimo.get("hora"),
        },
        "referencia": {
            "origen": ref_origen,
            "valor": ref["valor"],
            "fecha": ref.get("fecha"),
            "visita": ref.get("visita"),
        },
        "delta": delta,
        "delta_abs": abs_delta,
        "delta_pct": pct,
        "derivado": bool(cfg.get("derivado")),
        "serie": [
            {
                "fecha": p.get("fecha"),
                "visita": p.get("visita"),
                "valor": p.get("valor"),
                "toma": p.get("toma"),
                "posicion": p.get("posicion"),
            }
            for p in puntos
        ],
    }


def _serie_imc(historico: dict) -> list[dict]:
    """IMC derivado de peso+talla de la misma visita. No se inventa entre visitas."""
    por_visita: dict[str, dict] = {}
    for visita in historico.get("visitas") or []:
        peso = talla = None
        for item in visita.get("mediciones") or []:
            if item.get("variable") == "peso":
                peso = _numero(item.get("valor"))
            if item.get("variable") == "talla":
                talla = _numero(item.get("valor"))
        if peso is None or talla is None or talla <= 0:
            continue
        imc = round(peso / ((talla / 100) ** 2), 1)
        por_visita[visita["visita_id"]] = {
            "visita": visita.get("visita"),
            "visita_id": visita.get("visita_id"),
            "fecha": visita.get("fecha_clinica") or visita.get("fecha"),
            "valor": str(imc),
            "unidad": "kg/m²",
            "hora": None,
            "toma": None,
            "posicion": None,
            "basal_visita": visita.get("basal") is True,
            "referencia_alpha": None,
            "disponibilidad": "si",
            "derivado": True,
        }
    return sorted(por_visita.values(), key=lambda p: (p.get("fecha") or "", p.get("visita_id") or ""))


def listado_pacientes(
    session: Session,
    centro_id: int,
    protocolo: str = "",
    q: str = "",
    *,
    incluir_no_clinicos: bool = False,
) -> dict:
    proto = protocolo.strip()
    busqueda = q.strip().casefold()
    fuentes_ok = filtro_fuentes_clinicas(incluir_no_clinicos)
    identidad = resolver_protocolo(session, centro_id, proto) if proto else None
    etiquetas = list(identidad.aliases) if identidad else []
    canon_filtro = identidad.codigo_canonico if identidad else None
    if not busqueda:
        return {
            "protocolo": canon_filtro or proto or None,
            "q": None,
            "incluir_no_clinicos": incluir_no_clinicos,
            "fuentes": sorted(fuentes_ok),
            "pacientes": [],
            "total": 0,
        }

    nombres_id, nombres_idx = _nombres_screening()
    ids_por_nombre: set[str] = set()
    for nombre_cf, ids in nombres_idx.items():
        if busqueda in nombre_cf:
            ids_por_nombre.update(ids)

    consulta = select(MedicionHistorica).where(MedicionHistorica.centro_id == centro_id)
    if etiquetas:
        consulta = consulta.where(MedicionHistorica.protocolo.in_(etiquetas))
    if not incluir_no_clinicos:
        consulta = consulta.where(MedicionHistorica.fuente.in_(list(fuentes_ok)))
    filas_raw = list(session.scalars(consulta))
    filas, _ = dedupe_mediciones_lectura(filas_raw, canon=canon_filtro)

    por_participante: dict[str, list[MedicionHistorica]] = defaultdict(list)
    for fila in filas:
        por_participante[fila.participante].append(fila)

    cob = cobertura(session, centro_id, proto, incluir_no_clinicos=incluir_no_clinicos)
    cob_map = {(p["protocolo"], p["participante"]): p for p in cob.get("pacientes") or []}

    hall = hallazgos_clinicos(session, centro_id, protocolo=proto, incluir_no_clinicos=incluir_no_clinicos)
    hall_count: dict[tuple[str, str], int] = defaultdict(int)
    for h in hall.get("hallazgos") or []:
        if h.get("regla") in HALLAZGOS_EXCLUIDOS_360:
            continue
        prot_h = resolver_protocolo(session, centro_id, str(h.get("protocolo") or "")).codigo_canonico
        hall_count[(prot_h, h["participante"])] += 1

    pacientes = []
    for part, meds in sorted(por_participante.items(), key=lambda item: item[0].casefold()):
        nombre = nombres_id.get(part.casefold())
        protocols_fecha: dict[str, str] = {}
        for fila in meds:
            canon = resolver_protocolo(session, centro_id, fila.protocolo).codigo_canonico
            fecha = (fila.fecha_clinica or fila.fecha)
            clave = fecha.isoformat() if fecha else ""
            if clave >= protocols_fecha.get(canon, ""):
                protocols_fecha[canon] = clave
        protocolos = sorted(protocols_fecha.keys(), key=lambda c: protocols_fecha[c], reverse=True)
        if not protocolos:
            continue
        coincide = (
            busqueda in part.casefold()
            or any(busqueda in p.casefold() for p in protocolos)
            or (nombre and busqueda in nombre.casefold())
            or part in ids_por_nombre
        )
        if not coincide:
            continue
        prot = protocolos[0]
        meds_prot = [
            f for f in meds
            if resolver_protocolo(session, centro_id, f.protocolo).codigo_canonico == prot
        ]
        meds_ord = sorted(
            meds_prot or meds,
            key=lambda f: (
                (f.fecha_clinica or f.fecha).isoformat() if (f.fecha_clinica or f.fecha) else "",
                f.visita_origen,
            ),
        )
        ultima = meds_ord[-1]
        pesos = [f for f in meds_ord if f.variable == "peso"]
        basal_peso = next((f for f in pesos if f.es_basal), None)
        ultimo_peso = pesos[-1] if pesos else None
        delta_peso = None
        if ultimo_peso and basal_peso:
            u = _numero(ultimo_peso.valor)
            b = _numero(basal_peso.valor)
            if u is not None and b is not None:
                delta_peso = round(u - b, 2)
        pas = [f for f in meds_ord if f.variable == "pa_sistolica"]
        pad = [f for f in meds_ord if f.variable == "pa_diastolica"]
        cob_p = cob_map.get((prot, part)) or {}
        hall_total = sum(hall_count.get((p, part), 0) for p in protocolos)
        pacientes.append({
            "protocolo": prot,
            "protocolos": protocolos,
            "participante": part,
            "nombre": nombre,
            "ultima_visita": ultima.visita,
            "ultima_fecha": (ultima.fecha_clinica or ultima.fecha).isoformat() if (ultima.fecha_clinica or ultima.fecha) else None,
            "ultimo_peso": ultimo_peso.valor if ultimo_peso else None,
            "delta_peso_basal": delta_peso,
            "ultima_pa": (
                f"{pas[-1].valor}/{pad[-1].valor}" if pas and pad else (pas[-1].valor if pas else None)
            ),
            "cobertura": {
                "visitas_total": cob_p.get("visitas_total", 0),
                "completas": cob_p.get("completas", 0),
                "parciales": cob_p.get("parciales", 0),
                "sin_mediciones": cob_p.get("sin_mediciones", 0),
            },
            "hallazgos": hall_total,
        })
    return {
        "protocolo": canon_filtro or proto or None,
        "q": q or None,
        "incluir_no_clinicos": incluir_no_clinicos,
        "fuentes": sorted(fuentes_ok),
        "pacientes": pacientes,
        "total": len(pacientes),
    }


def paciente_360(session: Session, centro_id: int, participante: str, protocolo: str) -> dict:
    identidad = resolver_protocolo(session, centro_id, protocolo)
    historico = consultar(session, centro_id, participante, protocolo)
    etiquetas = list(identidad.aliases) or [identidad.codigo_canonico]
    filas_raw = list(session.scalars(
        select(MedicionHistorica).where(
            MedicionHistorica.centro_id == centro_id,
            MedicionHistorica.participante == participante,
            MedicionHistorica.protocolo.in_(etiquetas),
        )
    ))
    filas, _ = dedupe_mediciones_lectura(filas_raw, canon=identidad.codigo_canonico)
    por_origen: dict[tuple, int] = {}
    for f in filas:
        por_origen[(f.visita_origen, f.variable, f.toma or 0)] = f.id
    for visita in historico.get("visitas") or []:
        for item in visita.get("mediciones") or []:
            item["medicion_id"] = por_origen.get((visita["visita_id"], item["variable"], item.get("toma") or 0))

    cob = cobertura(session, centro_id, protocolo, participante)
    cob_p = (cob.get("pacientes") or [{}])[0] if cob.get("pacientes") else {}

    tarjetas = []
    series_por_id: dict[str, list] = {}
    for cfg in TARJETAS_360:
        if cfg["variable"] == "imc":
            pts = _serie_imc(historico)
        else:
            pts = _puntos_variable(historico, cfg["variable"])
        series_por_id[cfg["id"]] = pts
        tarjeta = _tarjeta_desde_puntos(cfg, pts)
        if tarjeta:
            tarjetas.append(tarjeta)

    timeline = []
    for visita in historico.get("visitas") or []:
        timeline.append({
            "visita": visita.get("visita"),
            "visita_id": visita.get("visita_id"),
            "fecha": visita.get("fecha_clinica") or visita.get("fecha"),
            "basal": visita.get("basal"),
            "rol_visita": visita.get("rol_visita") or "desconocido",
            "captura": visita.get("captura"),
        })

    ea_visitas = []
    for visita in historico.get("visitas") or []:
        for item in visita.get("mediciones") or []:
            if item.get("variable") != "eventos_adversos":
                continue
            ea_visitas.append({
                "visita": visita.get("visita"),
                "visita_id": visita.get("visita_id"),
                "fecha": visita.get("fecha_clinica") or visita.get("fecha"),
                "valor": item.get("valor"),
                "disponibilidad": item.get("disponibilidad") or "si",
                "referencia_alpha": item.get("referencia_alpha"),
            })

    # Vista de un paciente concreto: no ocultar por procedencia (el listado sí filtra).
    hall = hallazgos_clinicos(
        session, centro_id, protocolo=protocolo, participante=participante, incluir_no_clinicos=True
    )
    hallazgos_360 = []
    for h in hall.get("hallazgos") or []:
        if h.get("regla") in HALLAZGOS_EXCLUIDOS_360:
            continue
        tipo = {
            "pa_antes_fci": "inconsistencia",
            "peso_llamativo": "variacion_llamativa",
        }.get(h.get("regla"), "informacion")
        hallazgos_360.append({**h, "tipo": tipo})
    for item in hall.get("no_evaluables") or []:
        hallazgos_360.append({
            "regla": "informacion_insuficiente",
            "tipo": "informacion_insuficiente",
            "protocolo": identidad.codigo_canonico,
            "participante": participante,
            "visita": item.get("visita"),
            "visita_id": item.get("visita_id"),
            "certeza": "no_evaluable",
            "evidencia": {"motivo": item.get("motivo")},
        })

    syncs = [f.importado_en for f in filas if f.importado_en]
    fechas = [(f.fecha_clinica or f.fecha) for f in filas if (f.fecha_clinica or f.fecha)]
    ultima_visita = timeline[-1] if timeline else None
    protocolos_disponibles = _protocolos_participante(session, centro_id, participante, incluir_no_clinicos=True)
    if identidad.codigo_canonico not in protocolos_disponibles:
        protocolos_disponibles = [identidad.codigo_canonico, *protocolos_disponibles]
    nombres_id, _ = _nombres_screening()
    nombre = nombres_id.get(participante.casefold())

    return {
        "protocolo": identidad.codigo_canonico,
        "protocolo_consulta": protocolo,
        "protocolos_disponibles": protocolos_disponibles,
        "participante": participante,
        "nombre": nombre,
        "encabezado": {
            "ultima_visita": ultima_visita.get("visita") if ultima_visita else None,
            "ultima_fecha": ultima_visita.get("fecha") if ultima_visita else None,
            "ultima_medicion": max(fechas).isoformat() if fechas else None,
            "ultima_sincronizacion": max(syncs).isoformat() if syncs else None,
            "cobertura": {
                "visitas_total": cob_p.get("visitas_total", len(timeline)),
                "completas": cob_p.get("completas", 0),
                "parciales": cob_p.get("parciales", 0),
                "sin_mediciones": cob_p.get("sin_mediciones", 0),
            },
        },
        "tarjetas": tarjetas,
        "series": series_por_id,
        "timeline": timeline,
        "eventos_adversos": {
            "visitas": ea_visitas,
            "nota": "Cada fila es el flag de la visita, no el conteo de eventos individuales.",
        },
        "hallazgos": hallazgos_360,
        "historico": historico,
        "conflictos_identidad": historico.get("conflictos_identidad") or [],
        "config_tarjetas": list(TARJETAS_360),
        "laboratorio": paciente_laboratorio(session, centro_id, participante, protocolo),
    }
