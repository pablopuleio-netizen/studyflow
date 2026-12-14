#!/usr/bin/env python3
"""Overlay lab QA onto an existing 360 participant (for UI screenshots). Synthetic only."""

from __future__ import annotations

import hashlib
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.clinical.laboratorio_resultados import incorporar_lote
from app.clinical.models import Centro

PROTO = "GZVA"
PART = "DEMO-360"
FUENTE = "demo"
SEED = "20261208-lab-overlay"


def oid(tag: str) -> str:
    return "labov:" + hashlib.sha256(f"{SEED}:{tag}".encode()).hexdigest()[:24]


def main() -> int:
    engine = create_engine("postgresql+psycopg://studyflow:studyflow@clinical-db:5432/studyflow_clinical")
    Session = sessionmaker(bind=engine)
    with Session() as session:
        centro = session.scalar(select(Centro).where(Centro.codigo == "82687"))
        session.execute(text("SELECT set_config('app.centro_id', :c, true)"), {"c": str(centro.id)})
        base = date(2026, 1, 10)
        series = {
            "creatinina": ([0.9, 0.92, 0.95, 1.35], "mg/dL", 0.6, 1.2),
            "tfge": ([92, 90, 88, 62], "mL/min/1.73m²", 60, 120),
            "potasio": ([4.2, 4.1, 4.3, 4.0], "mEq/L", 3.5, 5.1),
            "sodio": ([140, 139, 141, 138], "mEq/L", 136, 145),
            "hemoglobina": ([13.8, 13.6, 13.5, 13.4], "g/dL", 12, 16),
            "glucemia": ([98, 102, 105, 110], "mg/dL", 70, 100),
        }
        items = []
        for i, visita in enumerate(("V1", "V2", "V3", "V4")):
            dia = base + timedelta(days=28 * i)
            for codigo, (vals, unidad, rmin, rmax) in series.items():
                items.append({
                    "origen_id": oid(f"{visita}:{codigo}"),
                    "protocolo": PROTO,
                    "participante": PART,
                    "visita": visita,
                    "visita_origen": f"ov-{visita}",
                    "parametro_original": codigo,
                    "parametro_codigo": codigo,
                    "valor": str(vals[i]),
                    "valor_numerico": float(vals[i]),
                    "unidad_original": unidad,
                    "unidad_normalizada": unidad,
                    "ref_min": rmin,
                    "ref_max": rmax,
                    "laboratorio_origen": "central",
                    "tipo_muestra": "sangre",
                    "extraccion_en": datetime(dia.year, dia.month, dia.day, 8, 30, tzinfo=timezone.utc).isoformat(),
                    "resultado_en": dia.isoformat(),
                    "es_basal": i == 0,
                    "fuente": FUENTE,
                    "anormal_informado": codigo == "glucemia" and vals[i] > 100,
                })
        print(incorporar_lote(session, centro.id, items))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
