"""Seed sintético QA legado (protocolo QA-AUDIT / fuente demo).

Para el generador mejorado con trayectorias fisiológicas y casos ± conocidos,
usar seed_auditoria_qa_v2.py (protocolo QA-AUDIT-V2, fuente test, semilla fija).
Este script se conserva para no alterar el conjunto demo existente.
"""

from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import select, text

from app.clinical.auditoria_motor import evaluar_y_materializar
from app.clinical.database import SessionLocal, fijar_centro
from app.clinical.models import Centro, MedicionHistorica, Protocolo

AHORA = datetime.now(timezone.utc)
PROTO = "QA-AUDIT"
N_PART = 220
N_VISITAS = 8
VARS = [
    ("peso", "kg", 70),
    ("talla", "cm", 170),
    ("cintura", "cm", 90),
    ("pa_sistolica", "mmHg", 120),
    ("pa_diastolica", "mmHg", 80),
    ("fc", "lpm", 72),
]


def main() -> None:
    session = SessionLocal()
    try:
        session.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        centro = session.scalar(select(Centro).where(Centro.id == 7)) or session.scalar(select(Centro).limit(1))
        if centro is None:
            raise SystemExit("sin centro")
        fijar_centro(session, centro.id)
        session.execute(text(f"SELECT set_config('app.centro_id', '{centro.id}', true)"))

        proto = session.scalar(select(Protocolo).where(Protocolo.centro_id == centro.id, Protocolo.codigo == PROTO))
        if proto is None:
            session.add(
                Protocolo(
                    centro_id=centro.id,
                    codigo=PROTO,
                    titulo="Protocolo QA Auditoría",
                    estado="activo",
                    creado_en=AHORA,
                )
            )
            session.flush()

        existentes = {
            oid
            for (oid,) in session.execute(
                text("SELECT origen_id FROM medicion_historica WHERE centro_id=:c AND protocolo=:p"),
                {"c": centro.id, "p": PROTO},
            )
        }

        batch: list[MedicionHistorica] = []
        creadas = 0

        def flush_batch() -> None:
            nonlocal creadas
            if not batch:
                return
            session.add_all(batch)
            session.flush()
            creadas += len(batch)
            batch.clear()

        for i in range(N_PART):
            part = f"DEMO-QA-{i:04d}"
            for v in range(N_VISITAS):
                visita = f"V{v + 1}"
                vo = f"qa-{i}-{v}"
                fecha = date(2025, 1, 1) + timedelta(days=30 * v)
                for var, unidad, base in VARS:
                    valor = base
                    if var == "peso" and v == 3 and i % 11 == 0:
                        valor = base + 8
                    if var == "pa_sistolica" and v == 2 and i % 13 == 0:
                        valor = 100
                    if var == "pa_diastolica" and v == 2 and i % 13 == 0:
                        valor = 110
                    if var == "fc" and v == 4 and i % 17 == 0:
                        valor = 145
                    oid = f"{PROTO}|{part}|{vo}|{var}|0|demo"
                    if oid in existentes:
                        continue
                    existentes.add(oid)
                    batch.append(
                        MedicionHistorica(
                            centro_id=centro.id,
                            origen_id=oid,
                            protocolo=PROTO,
                            participante=part,
                            visita=visita,
                            visita_origen=vo,
                            fecha=fecha,
                            fecha_clinica=fecha,
                            es_basal=(v == 0 and var == "peso"),
                            rol_visita="basal" if v == 0 else "seguimiento",
                            variable=var,
                            toma=1 if var.startswith("pa") or var == "fc" else None,
                            valor=str(valor),
                            unidad=unidad,
                            unidad_canonica=unidad,
                            hora="09:00" if var.startswith("pa") or var == "fc" else None,
                            posicion="sentado" if var.startswith("pa") or var == "fc" else None,
                            disponibilidad="si",
                            referencia_alpha=f"qa-{var}",
                            fuente="demo",
                            importado_en=AHORA,
                        )
                    )
                if i % 19 == 0 and v == 1:
                    oid = f"{PROTO}|{part}|{vo}|expectativa|0|demo"
                    if oid not in existentes:
                        existentes.add(oid)
                        batch.append(
                            MedicionHistorica(
                                centro_id=centro.id,
                                origen_id=oid,
                                protocolo=PROTO,
                                participante=part,
                                visita=visita,
                                visita_origen=vo,
                                fecha=fecha,
                                fecha_clinica=fecha,
                                es_basal=False,
                                rol_visita="seguimiento",
                                variable="expectativa",
                                valor="cintura",
                                unidad=None,
                                disponibilidad="si",
                                referencia_alpha="qa-exp",
                                fuente="demo",
                                importado_en=AHORA,
                            )
                        )
                if len(batch) >= 500:
                    flush_batch()
            if i % 40 == 0:
                flush_batch()
        flush_batch()
        session.commit()

        session.execute(text(f"SELECT set_config('app.centro_id', '{centro.id}', true)"))
        fijar_centro(session, centro.id)
        total = session.execute(
            text("SELECT count(*) FROM medicion_historica WHERE centro_id=:c AND fuente='demo'"),
            {"c": centro.id},
        ).scalar()
        print(f"seed ok centro={centro.id} nuevas={creadas} demo_total={total}")

        t0 = datetime.now(timezone.utc)
        res = evaluar_y_materializar(session, centro.id, protocolo=PROTO)
        session.commit()
        ms = (datetime.now(timezone.utc) - t0).total_seconds() * 1000
        print(f"evaluar {ms:.0f}ms {res}")
        session.execute(text(f"SELECT set_config('app.centro_id', '{centro.id}', true)"))
        hallazgos = session.execute(
            text("SELECT count(*) FROM hallazgo_clinico WHERE centro_id=:c AND vigencia='vigente'"),
            {"c": centro.id},
        ).scalar()
        print(f"hallazgos_vigentes={hallazgos}")
    finally:
        session.close()


if __name__ == "__main__":
    main()
