"""Catálogo de reglas y parámetros orientativos QA (no criterios clínicos)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ReglaAuditoriaClinica, ReglaAuditoriaVersion

# Umbrales orientativos de calidad de datos — no requisitos protocolares ni diagnósticos.
PARAMETROS_QA_V1 = {
    "clin.peso_delta": {"delta_abs": 5.0, "delta_pct": 5.0, "unidad": "kg"},
    "clin.talla_delta": {"delta_abs": 2.0, "delta_pct": None, "unidad": "cm"},
    "clin.cintura_delta": {"delta_abs": 8.0, "delta_pct": None, "unidad": "cm"},
    "clin.pa_variacion": {"delta_pas": 30.0, "delta_pad": 20.0, "unidad": "mmHg"},
    "clin.pa_incompatible": {"regla": "pas_le_pad"},
    "clin.fc_inusual": {"min_lpm": 40.0, "max_lpm": 130.0},
    "clin.unidad_inconsistente": {},
    "clin.medicion_duplicada": {},
    "clin.repeticion_multiparametro": {"min_parametros": 4},
    "clin.discrepancia_fuentes": {},
    "clin.horario_inconsistente": {},
    "clin.cambio_historico": {"usar_umbrales_variable": True},
    "clin.dato_faltante_esperado": {},
    "lab.unidad_incompatible": {},
    "lab.duplicado": {},
    "lab.resultado_contradictorio": {},
    "lab.fecha_inconsistente": {},
    "lab.rango_incoherente": {},
    # Umbrales por analito viven en config/laboratorio_analitos.json; por_analito opcional aquí.
    "lab.cambio_llamativo": {"por_analito": {}},
}

REGLAS_META = [
    {
        "codigo": "clin.peso_delta",
        "categoria": "antropometria",
        "descripcion": "Variación llamativa de peso entre visitas o vs basal confirmado (umbrales orientativos QA).",
        "alcance": "serie_visitas",
    },
    {
        "codigo": "clin.talla_delta",
        "categoria": "antropometria",
        "descripcion": "Variación llamativa de talla entre visitas (umbrales orientativos QA).",
        "alcance": "serie_visitas",
    },
    {
        "codigo": "clin.cintura_delta",
        "categoria": "antropometria",
        "descripcion": "Variación llamativa de cintura entre visitas (umbrales orientativos QA).",
        "alcance": "serie_visitas",
    },
    {
        "codigo": "clin.pa_variacion",
        "categoria": "signos_vitales",
        "descripcion": "Variación llamativa de PAS/PAD entre visitas comparables (misma posición/toma cuando conste).",
        "alcance": "serie_visitas",
    },
    {
        "codigo": "clin.pa_incompatible",
        "categoria": "signos_vitales",
        "descripcion": "Valores incompatibles de PA (PAS ≤ PAD) en la misma toma.",
        "alcance": "visita",
    },
    {
        "codigo": "clin.fc_inusual",
        "categoria": "signos_vitales",
        "descripcion": "Frecuencia cardíaca fuera de rango orientativo QA.",
        "alcance": "visita",
    },
    {
        "codigo": "clin.unidad_inconsistente",
        "categoria": "unidades",
        "descripcion": "Inconsistencia entre unidad declarada y unidad canónica / valor.",
        "alcance": "visita",
    },
    {
        "codigo": "clin.medicion_duplicada",
        "categoria": "duplicidad",
        "descripcion": "Posibles mediciones duplicadas no conciliadas (mismo origen lógico, valores distintos vigentes).",
        "alcance": "visita",
    },
    {
        "codigo": "clin.repeticion_multiparametro",
        "categoria": "duplicidad",
        "descripcion": "Repetición exacta de ≥N parámetros independientes entre visitas consecutivas.",
        "alcance": "serie_visitas",
    },
    {
        "codigo": "clin.discrepancia_fuentes",
        "categoria": "transcripcion",
        "descripcion": "Discrepancia entre fuentes comparables con identidad de visita común confirmada (fixtures QA).",
        "alcance": "visita",
    },
    {
        "codigo": "clin.horario_inconsistente",
        "categoria": "horarios",
        "descripcion": "Inconsistencias de horarios entre FCI y signos vitales cuando ambas horas constan.",
        "alcance": "visita",
    },
    {
        "codigo": "clin.cambio_historico",
        "categoria": "historial",
        "descripcion": "Cambio histórico con magnitud que sugiere revisión (no el mero hecho de haberse modificado).",
        "alcance": "visita",
    },
    {
        "codigo": "clin.dato_faltante_esperado",
        "categoria": "completitud",
        "descripcion": "Dato faltante solo con evidencia explícita de expectativa (variable expectativa).",
        "alcance": "visita",
    },
    # Etapa 4A — calidad de datos de laboratorio (no criterios clínicos/protocolo).
    {
        "codigo": "lab.unidad_incompatible",
        "categoria": "laboratorio",
        "descripcion": "Unidad incompatible con el catálogo del analito (sin conversión automática).",
        "alcance": "determinacion",
    },
    {
        "codigo": "lab.duplicado",
        "categoria": "laboratorio",
        "descripcion": "Duplicados de laboratorio no conciliados (misma identidad lógica, orígenes distintos).",
        "alcance": "determinacion",
    },
    {
        "codigo": "lab.resultado_contradictorio",
        "categoria": "laboratorio",
        "descripcion": "Resultados contradictorios para la misma determinación lógica.",
        "alcance": "determinacion",
    },
    {
        "codigo": "lab.fecha_inconsistente",
        "categoria": "laboratorio",
        "descripcion": "Inconsistencias de fechas de extracción/resultado/importación.",
        "alcance": "determinacion",
    },
    {
        "codigo": "lab.rango_incoherente",
        "categoria": "laboratorio",
        "descripcion": "Rango de referencia incoherente (mínimo > máximo). Distinto de valor fuera de rango.",
        "alcance": "determinacion",
    },
    {
        "codigo": "lab.cambio_llamativo",
        "categoria": "laboratorio",
        "descripcion": "Cambio llamativo entre resultados comparables (umbrales orientativos del catálogo de analitos).",
        "alcance": "serie",
    },
]


def asegurar_catalogo(session: Session, ahora: datetime | None = None) -> list[dict]:
    ahora = ahora or datetime.now(timezone.utc)
    salida = []
    for meta in REGLAS_META:
        regla = session.scalar(select(ReglaAuditoriaClinica).where(ReglaAuditoriaClinica.codigo == meta["codigo"]))
        if regla is None:
            regla = ReglaAuditoriaClinica(
                codigo=meta["codigo"],
                categoria=meta["categoria"],
                descripcion=meta["descripcion"],
                familia="general",
                alcance=meta["alcance"],
                activa=True,
                creado_en=ahora,
            )
            session.add(regla)
            session.flush()
        ver = session.scalar(
            select(ReglaAuditoriaVersion).where(
                ReglaAuditoriaVersion.regla_id == regla.id,
                ReglaAuditoriaVersion.centro_id.is_(None),
                ReglaAuditoriaVersion.protocolo.is_(None),
                ReglaAuditoriaVersion.version == 1,
            )
        )
        if ver is None:
            ver = ReglaAuditoriaVersion(
                regla_id=regla.id,
                centro_id=None,
                protocolo=None,
                version=1,
                parametros=dict(PARAMETROS_QA_V1.get(meta["codigo"]) or {}),
                etiqueta="umbrales orientativos QA — no requisitos clínicos",
                creado_en=ahora,
            )
            session.add(ver)
            session.flush()
        salida.append(
            {
                "codigo": regla.codigo,
                "categoria": regla.categoria,
                "descripcion": regla.descripcion,
                "familia": regla.familia,
                "alcance": regla.alcance,
                "version": ver.version,
                "parametros": ver.parametros,
                "etiqueta": ver.etiqueta,
            }
        )
    session.flush()
    return salida


def parametros_efectivos(
    session: Session,
    codigo: str,
    centro_id: int,
    protocolo: str = "",
    *,
    asegurar: bool = True,
) -> tuple[int, dict, str]:
    """Prioridad: centro+protocolo > centro > global."""
    if asegurar:
        asegurar_catalogo(session)
    regla = session.scalar(select(ReglaAuditoriaClinica).where(ReglaAuditoriaClinica.codigo == codigo))
    if regla is None:
        return 1, dict(PARAMETROS_QA_V1.get(codigo) or {}), "umbrales orientativos QA"
    proto = (protocolo or "").strip() or None
    candidatos = list(
        session.scalars(
            select(ReglaAuditoriaVersion)
            .where(ReglaAuditoriaVersion.regla_id == regla.id)
            .order_by(ReglaAuditoriaVersion.version.desc())
        )
    )
    def score(v: ReglaAuditoriaVersion) -> tuple:
        return (
            2 if v.centro_id == centro_id and v.protocolo == proto and proto else
            1 if v.centro_id == centro_id and v.protocolo is None else
            0 if v.centro_id is None and v.protocolo is None else -1,
            v.version,
        )
    elegidos = [v for v in candidatos if score(v)[0] >= 0]
    if not elegidos:
        return 1, dict(PARAMETROS_QA_V1.get(codigo) or {}), "umbrales orientativos QA"
    best = max(elegidos, key=score)
    return best.version, dict(best.parametros or {}), best.etiqueta
