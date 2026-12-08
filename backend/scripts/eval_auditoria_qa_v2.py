"""Evalúa QA-AUDIT-V2 contra qa_auditoria_v2_esperado.json.

No modifica reglas/umbrales. No toca QA-AUDIT demo legado.
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import select, text

from app.clinical.auditoria_motor import evaluar_y_materializar
from app.clinical.database import SessionLocal, fijar_centro
from app.clinical.models import HallazgoClinico

PROTO = "QA-AUDIT-V2"
ESPERADO = Path(__file__).with_name("qa_auditoria_v2_esperado.json")


def main() -> None:
    if not ESPERADO.exists():
        raise SystemExit(f"falta {ESPERADO}; ejecutar seed_auditoria_qa_v2.py primero")

    meta = json.loads(ESPERADO.read_text(encoding="utf-8"))
    casos = [c for c in meta["casos"] if c.get("polaridad") in {"positivo", "negativo"}]

    s = SessionLocal()
    try:
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        fijar_centro(s, 7)

        n_med = s.execute(
            text("SELECT count(*) FROM medicion_historica WHERE protocolo=:p"),
            {"p": PROTO},
        ).scalar()
        print(f"protocolo={PROTO} seed={meta.get('seed')} mediciones={n_med} casos_metricas={len(casos)}")

        t0 = datetime.now(timezone.utc)
        res = evaluar_y_materializar(s, 7, protocolo=PROTO)
        s.commit()
        ms = (datetime.now(timezone.utc) - t0).total_seconds() * 1000
        print(f"evaluar_ms={ms:.0f} {res}")

        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        fijar_centro(s, 7)
        hallazgos = list(
            s.scalars(
                select(HallazgoClinico).where(
                    HallazgoClinico.protocolo == PROTO,
                    HallazgoClinico.vigencia == "vigente",
                )
            )
        )
        print(f"hallazgos_vigentes_v2={len(hallazgos)}")

        por_regla_det = defaultdict(int)
        for h in hallazgos:
            por_regla_det[h.regla_codigo] += 1

        def match(caso, h: HallazgoClinico) -> bool:
            if h.regla_codigo != caso["regla"]:
                return False
            if h.participante != caso["participante"]:
                return False
            visita = caso.get("visita")
            if visita and h.visita != visita:
                return False
            return True

        tp = fn = tn = fp = 0
        por_regla = defaultdict(lambda: {"tp": 0, "fn": 0, "tn": 0, "fp": 0})
        detalle = []

        for caso in casos:
            regla = caso["regla"]
            hits = [h for h in hallazgos if match(caso, h)]
            if caso["polaridad"] == "positivo":
                if hits:
                    tp += 1
                    por_regla[regla]["tp"] += 1
                    detalle.append({"caso": caso["caso_id"], "resultado": "TP", "hits": len(hits)})
                else:
                    fn += 1
                    por_regla[regla]["fn"] += 1
                    detalle.append({"caso": caso["caso_id"], "resultado": "FN", "hits": 0})
            else:
                # Negativo: cualquier hallazgo de la regla en el participante (visita opcional) es FP.
                if caso.get("visita"):
                    bad = hits
                else:
                    bad = [h for h in hallazgos if h.regla_codigo == regla and h.participante == caso["participante"]]
                if bad:
                    fp += 1
                    por_regla[regla]["fp"] += 1
                    detalle.append({"caso": caso["caso_id"], "resultado": "FP", "hits": len(bad)})
                else:
                    tn += 1
                    por_regla[regla]["tn"] += 1
                    detalle.append({"caso": caso["caso_id"], "resultado": "TN", "hits": 0})

        sens = (tp / (tp + fn)) if (tp + fn) else None
        espec = (tn / (tn + fp)) if (tn + fp) else None
        print("--- metricas_casos_conocidos ---")
        print(f"TP={tp} FN={fn} TN={tn} FP={fp}")
        print(f"sensibilidad={sens:.3f}" if sens is not None else "sensibilidad=n/a")
        print(f"especificidad={espec:.3f}" if espec is not None else "especificidad=n/a")
        print(f"falsos_positivos={fp} falsos_negativos={fn}")
        print(f"rendimiento_evaluar_ms={ms:.0f}")
        print("--- por_regla ---")
        for regla in sorted(por_regla):
            m = por_regla[regla]
            den_s = m["tp"] + m["fn"]
            den_e = m["tn"] + m["fp"]
            s_r = (m["tp"] / den_s) if den_s else None
            e_r = (m["tn"] / den_e) if den_e else None
            print(
                f"{regla}\tTP={m['tp']} FN={m['fn']} TN={m['tn']} FP={m['fp']}"
                f"\tsens={s_r if s_r is None else round(s_r, 3)}"
                f"\tespec={e_r if e_r is None else round(e_r, 3)}"
                f"\tdetectados_v2={por_regla_det.get(regla, 0)}"
            )
        fallos = [d for d in detalle if d["resultado"] in {"FN", "FP"}]
        if fallos:
            print("--- fallos ---")
            for f in fallos:
                print(f)
        else:
            print("fallos=[]")
    finally:
        s.close()


if __name__ == "__main__":
    main()
