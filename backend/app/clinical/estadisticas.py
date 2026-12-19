"""Series de evolución y Paciente 360° a partir de medicion_historica."""

from __future__ import annotations

import json
import time
from collections import defaultdict

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .auditoria_clinica import hallazgos as hallazgos_clinicos
from .catalogo_alpha import buscar as buscar_catalogo
from .historico import cobertura, consultar, opciones
from .laboratorio_resultados import paciente_laboratorio
from .models import HallazgoClinico, MedicionHistorica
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


_NOMBRES_CACHE: tuple[float, dict[str, str], dict[str, set[str]], dict[str, str]] | None = None
_NOMBRES_TTL_S = 600


def _nombres_screening(*, permitir_red: bool = False) -> tuple[dict[str, str], dict[str, set[str]], dict[str, str]]:
    """Nombres de Screening. La búsqueda usa la copia local; la ficha puede refrescar Drive."""
    global _NOMBRES_CACHE
    ahora = time.monotonic()
    if _NOMBRES_CACHE and ahora - _NOMBRES_CACHE[0] < _NOMBRES_TTL_S:
        return _NOMBRES_CACHE[1], _NOMBRES_CACHE[2], _NOMBRES_CACHE[3]
    por_id: dict[str, str] = {}
    por_nombre: dict[str, set[str]] = defaultdict(set)
    copia: dict = {}
    try:
        from . import screening

        if screening.CACHE.is_file():
            edad = time.time() - screening.CACHE.stat().st_mtime
            if not permitir_red or edad < _NOMBRES_TTL_S:
                copia = json.loads(screening.CACHE.read_text(encoding="utf-8"))
        if not copia and permitir_red:
            copia = screening.leer()
    except Exception:
        copia = {}
    candidatos: dict[str, list[str]] = defaultdict(list)
    hojas_vistas: dict[str, list[str]] = defaultdict(list)
    for fila in copia.get("filas") or []:
        part = str(fila.get("participante") or "").strip()
        nombre = str(fila.get("nombre") or "").strip()
        hoja = " ".join(str(fila.get("hoja") or "").split())
        if not part or not nombre or nombre.casefold() in {"no informado", "sin nombre"}:
            continue
        candidatos[part.casefold()].append(nombre)
        if hoja:
            hojas_vistas[part.casefold()].append(hoja)
        por_nombre[nombre.casefold()].add(part)
    hojas: dict[str, str] = {}
    for clave, nombres in candidatos.items():
        unicos = list(dict.fromkeys(nombres))
        if len(unicos) == 1:
            por_id[clave] = unicos[0]
            hojas_unicas = list(dict.fromkeys(hojas_vistas.get(clave) or []))
            if len(hojas_unicas) == 1:
                hojas[clave] = hojas_unicas[0]
    for clave, (nombre, protocolo) in _nombres_calendario().items():
        if clave not in por_id:
            por_id[clave] = nombre
            por_nombre[nombre.casefold()].add(clave)
            if protocolo and clave not in hojas:
                hojas[clave] = protocolo
    _NOMBRES_CACHE = (ahora, por_id, por_nombre, hojas)
    return por_id, por_nombre, hojas


def _nombres_calendario() -> dict[str, tuple[str, str]]:
    """Nombres ya leídos en la agenda local. No abre Calendar ni trae teléfono ni dirección."""
    from . import screening

    agenda = screening.CACHE.parent.parent / "agenda"
    if not agenda.is_dir():
        return {}
    destino: dict[str, tuple[str, str]] = {}
    conflictos: set[str] = set()
    for path in agenda.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        for clave_lista in ("visits", "coordination"):
            for item in data.get(clave_lista) or []:
                if not isinstance(item, dict):
                    continue
                pid = str(item.get("participant_id") or "").strip().casefold()
                nombre = " ".join(str(item.get("participant_name") or "").split())
                protocolo = " ".join(str(item.get("protocol") or "").split())
                if not pid or nombre.casefold() in {"", "no informado", "sin nombre"} or pid in conflictos:
                    continue
                previo = destino.get(pid)
                if previo and previo[0].casefold() != nombre.casefold():
                    destino.pop(pid, None)
                    conflictos.add(pid)
                    continue
                destino[pid] = (nombre, protocolo)
    return destino


def _indice_nombres(*, permitir_red: bool = False) -> tuple[dict[str, str], dict[str, str]]:
    indice = _nombres_screening(permitir_red=permitir_red)
    por_id = indice[0] if indice else {}
    hojas = indice[2] if len(indice) > 2 else {}
    return por_id, hojas


def _claves_participante(participante: str) -> list[str]:
    clave = (participante or "").strip()
    if not clave:
        return []
    claves: list[str] = []

    def agregar(valor: str) -> None:
        cf = valor.strip().casefold()
        if cf and cf not in claves:
            claves.append(cf)

    agregar(clave)
    partes = [parte for parte in clave.replace("_", "-").split("-") if parte]
    for parte in partes:
        if len(parte) >= 5:
            agregar(parte)
    for inicio in range(1, len(partes)):
        cola = "-".join(partes[inicio:])
        if sum(ch.isalnum() for ch in cola) >= 6:
            agregar(cola)
    return claves


def _resolver_nombre(participante: str, por_id: dict[str, str], hojas: dict[str, str] | None = None) -> tuple[str | None, str]:
    """Nombre de Screening y hoja del protocolo. Solo si hay una sola persona posible."""
    hojas = hojas or {}
    if not (participante or "").strip() or not por_id:
        return None, ""
    hallados: list[tuple[str, str]] = []
    vistos: set[str] = set()

    def sumar(clave: str) -> None:
        nombre = por_id.get(clave)
        if not nombre or nombre.casefold() in vistos:
            return
        vistos.add(nombre.casefold())
        hallados.append((nombre, hojas.get(clave, "")))

    for clave in _claves_participante(participante):
        sumar(clave)
    if len(hallados) == 1:
        return hallados[0]
    return None, ""


def _nombre_participante(participante: str, por_id: dict[str, str], hojas: dict[str, str] | None = None) -> str | None:
    nombre, _ = _resolver_nombre(participante, por_id, hojas)
    return nombre


def nombres_protocolo(session: Session, centro_id: int) -> dict[str, str]:
    """Hoja de Screening que nombra el protocolo, cuando los IDs coinciden."""
    por_id, hojas = _indice_nombres(permitir_red=False)
    if not por_id:
        return {}
    filas = session.execute(
        select(MedicionHistorica.protocolo, MedicionHistorica.participante)
        .where(MedicionHistorica.centro_id == centro_id)
        .distinct()
    )
    votos: dict[str, dict[str, int]] = defaultdict(dict)
    for protocolo, participante in filas:
        _, hoja = _resolver_nombre(str(participante or ""), por_id, hojas)
        if not hoja:
            continue
        clave = str(protocolo or "").strip().casefold()
        votos[clave][hoja] = votos[clave].get(hoja, 0) + 1
    salida: dict[str, str] = {}
    for clave, conteo in votos.items():
        hoja, cantidad = max(conteo.items(), key=lambda item: item[1])
        if len(conteo) == 1 or cantidad * 2 >= sum(conteo.values()):
            salida[clave] = hoja
    return salida


def enriquecer_catalogo(session: Session, centro_id: int, protocolos: list[dict]) -> list[dict]:
    nombres = nombres_protocolo(session, centro_id)
    for item in protocolos:
        item["nombre_completo"] = nombres.get(str(item.get("codigo") or "").strip().casefold(), "")
    return protocolos


def _participantes_con_nombre(session: Session, centro_id: int, busqueda: str, por_id: dict[str, str]) -> list[str]:
    texto = (busqueda or "").strip().casefold()
    if len(texto) < 3 or not por_id:
        return []
    filas = session.scalars(
        select(MedicionHistorica.participante).where(MedicionHistorica.centro_id == centro_id).distinct()
    )
    hallados: list[str] = []
    for part in filas:
        participante = str(part or "")
        nombre = _nombre_participante(participante, por_id)
        if nombre and texto in nombre.casefold():
            hallados.append(participante)
            if len(hallados) >= 200:
                break
    return hallados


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
    if not busqueda and not proto:
        return {
            "protocolo": None,
            "q": None,
            "incluir_no_clinicos": incluir_no_clinicos,
            "fuentes": sorted(fuentes_ok),
            "pacientes": [],
            "total": 0,
        }

    nombres_id, hojas = _indice_nombres(permitir_red=False)
    ids_por_nombre = _participantes_con_nombre(session, centro_id, busqueda, nombres_id) if busqueda else []

    catalogo = buscar_catalogo(session, centro_id, "")
    por_alpha = {h["alpha_id"]: h for h in catalogo}
    veces_etiqueta: dict[str, int] = {}
    for hit in catalogo:
        et = str(hit.get("etiqueta") or "").strip().casefold()
        if et:
            veces_etiqueta[et] = veces_etiqueta.get(et, 0) + 1

    def _etiqueta_propia(hit: dict) -> str:
        et = str(hit.get("etiqueta") or "").strip()
        if et and veces_etiqueta.get(et.casefold(), 0) == 1:
            return et
        return ""

    if proto:
        for hit in catalogo:
            claves = {hit["codigo"].casefold(), hit["alpha_id"].casefold()}
            if proto.casefold() not in claves:
                continue
            ident_hit = resolver_protocolo(session, centro_id, hit["codigo"])
            etiquetas.extend(ident_hit.aliases or [ident_hit.codigo_canonico])
            etiquetas.append(hit["alpha_id"])
            etiquetas.append(hit["codigo"])
            propia = _etiqueta_propia(hit)
            if propia:
                etiquetas.append(propia)
        etiquetas.append(proto)
        if identidad:
            etiquetas.extend(identidad.aliases or [identidad.codigo_canonico])
        etiquetas = list(dict.fromkeys(etiquetas))

    candidatos = select(MedicionHistorica.participante).where(MedicionHistorica.centro_id == centro_id)
    if busqueda:
        like = f"%{busqueda}%"
        hits = [
            h for h in catalogo
            if busqueda in f"{h['codigo']} {h['etiqueta']} {h['alpha_id']}".casefold()
        ]
        etiquetas_catalogo: list[str] = []
        for hit in hits:
            ident_hit = resolver_protocolo(session, centro_id, hit["codigo"])
            etiquetas_catalogo.extend(ident_hit.aliases or [ident_hit.codigo_canonico])
            etiquetas_catalogo.append(hit["alpha_id"])
            etiquetas_catalogo.append(hit["codigo"])
            propia = _etiqueta_propia(hit)
            if propia:
                etiquetas_catalogo.append(propia)
        coincide_sql = [
            MedicionHistorica.participante.ilike(like),
            MedicionHistorica.protocolo.ilike(like),
        ]
        if etiquetas_catalogo:
            coincide_sql.append(MedicionHistorica.protocolo.in_(list(dict.fromkeys(etiquetas_catalogo))))
        if ids_por_nombre:
            coincide_sql.append(MedicionHistorica.participante.in_(list(ids_por_nombre)[:200]))
        candidatos = candidatos.where(or_(*coincide_sql))
    if etiquetas:
        candidatos = candidatos.where(MedicionHistorica.protocolo.in_(etiquetas))
    if not incluir_no_clinicos:
        candidatos = candidatos.where(MedicionHistorica.fuente.in_(list(fuentes_ok)))
    partes = list(session.scalars(candidatos.distinct().limit(400)))
    if not partes:
        return {
            "protocolo": canon_filtro or proto or None,
            "q": q or None,
            "incluir_no_clinicos": incluir_no_clinicos,
            "fuentes": sorted(fuentes_ok),
            "pacientes": [],
            "total": 0,
        }

    base_filtro = [
        MedicionHistorica.centro_id == centro_id,
        MedicionHistorica.participante.in_(partes),
    ]
    if not incluir_no_clinicos:
        base_filtro.append(MedicionHistorica.fuente.in_(list(fuentes_ok)))
    visitas = session.execute(
        select(
            MedicionHistorica.participante,
            MedicionHistorica.protocolo,
            MedicionHistorica.visita,
            MedicionHistorica.visita_origen,
            MedicionHistorica.fecha_clinica,
            MedicionHistorica.fecha,
        ).where(*base_filtro).distinct()
    ).all()
    vitales_raw = list(session.scalars(
        select(MedicionHistorica).where(
            *base_filtro,
            MedicionHistorica.variable.in_(["peso", "pa_sistolica", "pa_diastolica"]),
        )
    ))
    vitales, _ = dedupe_mediciones_lectura(vitales_raw, canon=canon_filtro)
    por_visitas: dict[str, list] = defaultdict(list)
    for fila in visitas:
        por_visitas[fila.participante].append(fila)
    por_vital: dict[str, list[MedicionHistorica]] = defaultdict(list)
    for fila in vitales:
        por_vital[fila.participante].append(fila)

    hall_count: dict[tuple[str, str], int] = defaultdict(int)
    resueltos: dict[str, str] = {}

    def _canon_visible(fila_protocolo: str) -> str:
        clave = str(fila_protocolo or "")
        if clave in resueltos:
            return resueltos[clave]
        canon = resolver_protocolo(session, centro_id, clave).codigo_canonico
        conocido = por_alpha.get(canon) or por_alpha.get(clave)
        if conocido and not str(conocido["codigo"]).isdigit():
            canon = str(conocido["codigo"])
        resueltos[clave] = canon
        return canon

    hall_rows = session.execute(
        select(HallazgoClinico.protocolo, HallazgoClinico.participante, func.count())
        .where(
            HallazgoClinico.centro_id == centro_id,
            HallazgoClinico.participante.in_(partes),
            HallazgoClinico.vigencia == "vigente",
        )
        .group_by(HallazgoClinico.protocolo, HallazgoClinico.participante)
    )
    for prot_h, part_h, total_h in hall_rows:
        if not part_h:
            continue
        hall_count[(_canon_visible(str(prot_h or "")), part_h)] += int(total_h or 0)

    pacientes = []
    for part, visitas_part in sorted(por_visitas.items(), key=lambda item: item[0].casefold()):
        nombre = _nombre_participante(part, nombres_id, hojas)
        protocols_fecha: dict[str, str] = {}
        for fila in visitas_part:
            canon = _canon_visible(fila.protocolo)
            fecha = (fila.fecha_clinica or fila.fecha)
            clave = fecha.isoformat() if fecha else ""
            if clave >= protocols_fecha.get(canon, ""):
                protocols_fecha[canon] = clave
        protocolos = sorted(protocols_fecha.keys(), key=lambda c: protocols_fecha[c], reverse=True)
        if not protocolos:
            continue
        if busqueda:
            coinciden = [p for p in protocolos if busqueda in p.casefold()]
            prot = coinciden[0] if coinciden else protocolos[0]
        elif proto:
            elegido = proto.casefold()
            prot = next((p for p in protocolos if elegido in p.casefold()), protocolos[0])
        else:
            prot = protocolos[0]
        vis_prot = [f for f in visitas_part if _canon_visible(f.protocolo) == prot] or visitas_part
        vis_ord = sorted(
            vis_prot,
            key=lambda f: (
                (f.fecha_clinica or f.fecha).isoformat() if (f.fecha_clinica or f.fecha) else "",
                f.visita_origen or "",
            ),
        )
        ultima = vis_ord[-1]
        meds_ord = sorted(
            [f for f in por_vital.get(part, []) if _canon_visible(f.protocolo) == prot],
            key=lambda f: (
                (f.fecha_clinica or f.fecha).isoformat() if (f.fecha_clinica or f.fecha) else "",
                f.visita_origen,
            ),
        )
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
        visitas_total = len({f.visita_origen for f in vis_ord})
        cob_p = {
            "visitas_total": visitas_total,
            "completas": visitas_total,
            "parciales": 0,
            "sin_mediciones": 0,
        }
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
    pacientes.sort(key=lambda fila: ((fila.get("nombre") or fila["participante"]).casefold(), fila["participante"].casefold()))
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
    nombres_id, hojas = _indice_nombres(permitir_red=True)
    nombre = _nombre_participante(participante, nombres_id, hojas)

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
