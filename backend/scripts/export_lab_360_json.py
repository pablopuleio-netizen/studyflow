#!/usr/bin/env python3
"""Exporta JSON de Laboratorio 360 (DEMO-360) para capturas UI estáticas."""

import json
from pathlib import Path

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.clinical.laboratorio_resultados import paciente_laboratorio
from app.clinical.models import Centro

OUT = Path("/app/scripts/_lab360_demo.json")

engine = create_engine("postgresql+psycopg://studyflow:studyflow@clinical-db:5432/studyflow_clinical")
with Session(engine) as s:
    s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
    c = s.scalar(select(Centro).where(Centro.codigo == "82687"))
    data = paciente_laboratorio(s, c.id, "DEMO-360", "GZVA")
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print({"ok": True, "path": str(OUT), "tarjetas": len([t for t in data["tarjetas"] if t.get("ultimo")])})
