#!/usr/bin/env python3
"""Overlay lab QA sintético sobre un participante visible en listado Alpha (solo captura UI)."""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.clinical.laboratorio_resultados import incorporar_lote
from app.clinical.models import Centro, MedicionHistorica

SEED = "20261208-lab-ui"
FUENTE = "test"


def oid(tag: str) -> str:
    return "labui:" + hashlib.sha256(f"{SEED}:{tag}".encode()).hexdigest()[:24]


def main() -> None:
    engine = create_engine("postgresql+psycopg://studyflow:studyflow@clinical-db:5432/studyflow_clinical")
    with Session(engine) as s:
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        c = s.scalar(select(Centro).where(Centro.codigo == "82687"))
        fila = s.scalars(
            select(MedicionHistorica).where(
                MedicionHistorica.centro_id == c.id,
                MedicionHistorica.fuente == "alpha",
            ).limit(1)
        ).first()
        if not fila:
            print({"error": "sin alpha"})
            return
        proto, part = fila.protocolo, fila.participante
        base = date(2026, 1, 10)
        series = {
            "creatinina": ([0.9, 0.92, 0.95, 1.35], "mg/dL", 0.6, 1.2),
            "tfge": ([92, 90, 88, 62], "mL/min/1.73m²", 60, 120),
            "potasio": ([4.2, 4.1, 4.3, 4.0], "mEq/L", 3.5, 5.1),
            "sodio": ([140, 139, 141, 138], "mEq/L", 136, 145),
            "hemoglobina": ([13.8, 13.6, 13.5, 13.4], "g/dL", 12, 16),
            "glucemia": ([98, 102, 105, 110], "mg/dL", 70, 100),
            "got": ([22, 24, 23, 25], "U/L", 0, 40),
            "gpt": ([20, 21, 22, 24], "U/L", 0, 41),
        }
        items = []
        for i, visita in enumerate(("V1", "V2", "V3", "V4")):
            dia = base + timedelta(days=28 * i)
            for codigo, (vals, unidad, rmin, rmax) in series.items():
                items.append({
                    "origen_id": oid(f"{part}:{visita}:{codigo}"),
                    "protocolo": proto,
                    "participante": part,
                    "visita": visita,
                    "visita_origen": f"labui-{visita}",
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
                    "cs_ncs": "NCS" if codigo == "glucemia" and i == 3 else None,
                })
        print({"protocolo": proto, "participante": part, **incorporar_lote(s, c.id, items)})


if __name__ == "__main__":
    main()
