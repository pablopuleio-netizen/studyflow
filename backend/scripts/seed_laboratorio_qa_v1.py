#!/usr/bin/env python3
"""Seed sintético Etapa 4A — laboratorio QA aislado (fuente=test).

No consulta Alpha, no toca medicion_historica operativa ni módulos de circuito.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.clinical.auditoria_motor.servicio import evaluar_y_materializar
from app.clinical.laboratorio_resultados import incorporar_lote, paciente_laboratorio
from app.clinical.models import Centro, ResultadoLaboratorio

SEED = "20261208-lab-v1"
PROTO = "GZVA-LAB-QA"
PART = "LAB-QA-001"
FUENTE = "test"


def _oid(tag: str) -> str:
    return "labqa:" + hashlib.sha256(f"{SEED}:{tag}".encode()).hexdigest()[:24]


def _dt(d: date, h=9, m=0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, tzinfo=timezone.utc)


def _items() -> list[dict]:
    """Serie longitudinal prioritaria + casos intencionales de calidad."""
    base = date(2026, 1, 10)
    visitas = [
        ("V1", base, True),
        ("V2", base + timedelta(days=28), False),
        ("V3", base + timedelta(days=56), False),
        ("V4", base + timedelta(days=84), False),
    ]
    # Valores sintéticos estables (no clínicos).
    series = {
        "creatinina": [0.90, 0.92, 0.95, 1.35],  # V4 cambio llamativo
        "tfge": [92.0, 90.0, 88.0, 62.0],
        "potasio": [4.2, 4.1, 4.3, 4.0],
        "sodio": [140.0, 139.0, 141.0, 138.0],
        "urea": [32.0, 34.0, 33.0, 36.0],
        "glucemia": [98.0, 102.0, 105.0, 110.0],
        "hba1c": [5.6, 5.7, 5.7, 5.8],
        "hemoglobina": [13.8, 13.6, 13.5, 13.4],
        "hematocrito": [41.0, 40.5, 40.2, 40.0],
        "plaquetas": [220000, 215000, 218000, 210000],
        "got": [22.0, 24.0, 23.0, 25.0],
        "gpt": [20.0, 21.0, 22.0, 24.0],
        "bilirrubina": [0.6, 0.7, 0.6, 0.8],
    }
    refs = {
        "creatinina": (0.6, 1.2, "mg/dL"),
        "tfge": (60.0, 120.0, "mL/min/1.73m²"),
        "potasio": (3.5, 5.1, "mEq/L"),
        "sodio": (136.0, 145.0, "mEq/L"),
        "urea": (15.0, 45.0, "mg/dL"),
        "glucemia": (70.0, 100.0, "mg/dL"),
        "hba1c": (4.0, 5.7, "%"),
        "hemoglobina": (12.0, 16.0, "g/dL"),
        "hematocrito": (36.0, 48.0, "%"),
        "plaquetas": (150000.0, 400000.0, "10³/µL"),
        "got": (0.0, 40.0, "U/L"),
        "gpt": (0.0, 41.0, "U/L"),
        "bilirrubina": (0.2, 1.2, "mg/dL"),
    }
    items: list[dict] = []
    for i, (visita, dia, basal) in enumerate(visitas):
        for codigo, vals in series.items():
            rmin, rmax, unidad = refs[codigo]
            val = vals[i]
            items.append({
                "origen_id": _oid(f"{visita}:{codigo}"),
                "protocolo": PROTO,
                "participante": PART,
                "visita": visita,
                "visita_origen": f"{PROTO}-{visita}",
                "parametro_original": codigo,
                "parametro_codigo": codigo,
                "tipo_resultado": "numerico",
                "valor": str(val),
                "valor_numerico": float(val),
                "unidad_original": unidad,
                "unidad_normalizada": unidad,
                "ref_min": rmin,
                "ref_max": rmax,
                "laboratorio_origen": "central" if i % 2 == 0 else "local",
                "tipo_muestra": "sangre",
                "extraccion_en": _dt(dia, 8, 30).isoformat(),
                "resultado_en": dia.isoformat(),
                "anormal_informado": True if codigo == "glucemia" and val > 100 else False,
                "cs_ncs": "NCS" if codigo == "glucemia" and i == 3 else None,  # solo documentado
                "es_basal": basal,
                "fuente": FUENTE,
                "referencia_origen": f"seed/{SEED}/{visita}/{codigo}",
            })

    # Casos intencionales de calidad (inconsistencias de datos, no “fuera de rango”).
    v2 = visitas[1][1]
    # Unidad incompatible
    items.append({
        "origen_id": _oid("bad:unidad:creatinina"),
        "protocolo": PROTO,
        "participante": PART,
        "visita": "V2b",
        "visita_origen": f"{PROTO}-V2b-unidad",
        "parametro_original": "Creatinina",
        "parametro_codigo": "creatinina",
        "valor": "90",
        "valor_numerico": 90.0,
        "unidad_original": "umol/L",  # no aceptada sin equivalencia validada
        "ref_min": 0.6,
        "ref_max": 1.2,
        "extraccion_en": _dt(v2, 10).isoformat(),
        "resultado_en": v2.isoformat(),
        "fuente": FUENTE,
        "laboratorio_origen": "local",
        "tipo_muestra": "sangre",
    })
    # Rango incoherente (min > max) — distinto de valor fuera de rango
    items.append({
        "origen_id": _oid("bad:rango"),
        "protocolo": PROTO,
        "participante": PART,
        "visita": "V2c",
        "visita_origen": f"{PROTO}-V2c-rango",
        "parametro_original": "Potasio",
        "parametro_codigo": "potasio",
        "valor": "4.0",
        "valor_numerico": 4.0,
        "unidad_original": "mEq/L",
        "ref_min": 5.5,
        "ref_max": 3.5,
        "extraccion_en": _dt(v2, 11).isoformat(),
        "resultado_en": v2.isoformat(),
        "fuente": FUENTE,
    })
    # Fecha inconsistente
    items.append({
        "origen_id": _oid("bad:fecha"),
        "protocolo": PROTO,
        "participante": PART,
        "visita": "V2d",
        "visita_origen": f"{PROTO}-V2d-fecha",
        "parametro_original": "Sodio",
        "parametro_codigo": "sodio",
        "valor": "140",
        "valor_numerico": 140.0,
        "unidad_original": "mEq/L",
        "ref_min": 136,
        "ref_max": 145,
        "extraccion_en": _dt(v2 + timedelta(days=2), 9).isoformat(),
        "resultado_en": v2.isoformat(),  # resultado antes de extracción
        "fuente": FUENTE,
    })
    # Duplicados misma identidad lógica, orígenes distintos
    id_dup = hashlib.sha256(f"{PROTO}|{PART}|dup|urea".encode()).hexdigest()[:40]
    for suf, val in (("a", "34"), ("b", "34")):
        items.append({
            "origen_id": _oid(f"dup:urea:{suf}"),
            "identidad": id_dup,
            "protocolo": PROTO,
            "participante": PART,
            "visita": "V2e",
            "visita_origen": f"{PROTO}-V2e-dup",
            "parametro_original": "Urea",
            "parametro_codigo": "urea",
            "valor": val,
            "valor_numerico": float(val),
            "unidad_original": "mg/dL",
            "extraccion_en": _dt(v2, 12).isoformat(),
            "resultado_en": v2.isoformat(),
            "fuente": FUENTE,
        })
    # Contradictorios misma determinación
    for suf, val in (("a", "13.5"), ("b", "12.1")):
        items.append({
            "origen_id": _oid(f"contra:hb:{suf}"),
            "protocolo": PROTO,
            "participante": PART,
            "visita": "V2f",
            "visita_origen": f"{PROTO}-V2f-contra",
            "parametro_original": "Hemoglobina",
            "parametro_codigo": "hemoglobina",
            "valor": val,
            "valor_numerico": float(val),
            "unidad_original": "g/dL",
            "extraccion_en": _dt(v2, 13).isoformat(),
            "resultado_en": v2.isoformat(),
            "laboratorio_origen": "central",
            "fuente": FUENTE,
        })
    # Resultado ausente (ND) — no debe interpretarse como normal ni disparar fuera de rango
    items.append({
        "origen_id": _oid("nd:got"),
        "protocolo": PROTO,
        "participante": PART,
        "visita": "V3b",
        "visita_origen": f"{PROTO}-V3b-nd",
        "parametro_original": "GOT",
        "parametro_codigo": "got",
        "valor": "",
        "disponibilidad": "nd",
        "unidad_original": "U/L",
        "resultado_en": (base + timedelta(days=56)).isoformat(),
        "fuente": FUENTE,
    })
    return items


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="postgresql+psycopg://studyflow:studyflow@localhost:5432/studyflow")
    parser.add_argument("--centro", default="demo")
    args = parser.parse_args()

    engine = create_engine(args.db)
    SessionLocal = sessionmaker(bind=engine)
    t0 = time.perf_counter()
    with SessionLocal() as session:
        centro = session.scalar(select(Centro).where(Centro.codigo == args.centro))
        if centro is None:
            print(f"Centro {args.centro} no encontrado")
            return 1
        session.execute(text("SELECT set_config('app.centro_id', :c, true)"), {"c": str(centro.id)})
        items = _items()
        resumen = incorporar_lote(session, centro.id, items)
        t_import = time.perf_counter() - t0
        t1 = time.perf_counter()
        eval_res = evaluar_y_materializar(session, centro.id, protocolo=PROTO, participante=PART)
        session.commit()
        t_eval = time.perf_counter() - t1
        lab = paciente_laboratorio(session, centro.id, PART, PROTO)
        total = len(list(session.scalars(
            select(ResultadoLaboratorio).where(
                ResultadoLaboratorio.centro_id == centro.id,
                ResultadoLaboratorio.participante == PART,
                ResultadoLaboratorio.fuente == FUENTE,
            )
        )))
        print({
            "seed": SEED,
            "import": resumen,
            "total_resultados": total,
            "tarjetas_con_datos": len([t for t in lab["tarjetas"] if t.get("ultimo")]),
            "evaluacion": eval_res,
            "perf_s": {"import": round(t_import, 3), "evaluar": round(t_eval, 3)},
        })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
