#!/usr/bin/env python3
from time import perf_counter

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.clinical.estadisticas import listado_pacientes, paciente_360
from app.clinical.laboratorio_resultados import paciente_laboratorio
from app.clinical.models import Centro

engine = create_engine("postgresql+psycopg://studyflow:studyflow@clinical-db:5432/studyflow_clinical")
with Session(engine) as s:
    s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
    c = s.scalar(select(Centro).where(Centro.codigo == "82687"))
    t0 = perf_counter()
    lab = paciente_laboratorio(s, c.id, "DEMO-360", "GZVA")
    t1 = perf_counter()
    f = paciente_360(s, c.id, "DEMO-360", "GZVA")
    t2 = perf_counter()
    lista = listado_pacientes(s, c.id, q="DEMO-360")
    t3 = perf_counter()
    print({
        "lab_tarjetas": len([t for t in lab["tarjetas"] if t.get("ultimo")]),
        "creatinina_pts": lab["series"].get("creatinina", {}).get("total"),
        "ficha_tiene_lab": bool(f.get("laboratorio")),
        "listado_total": lista["total"],
        "perf_s": {
            "paciente_laboratorio": round(t1 - t0, 3),
            "paciente_360": round(t2 - t1, 3),
            "listado_q_DEMO360": round(t3 - t2, 3),
        },
    })
