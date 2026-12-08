"""Comparar baseline vs estado actual tras captura multiprotocolo."""
from datetime import datetime, timezone
import json
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.clinical.protocolo_identidad import dedupe_mediciones_lectura


def main() -> None:
    baseline_path = Path(__file__).resolve().parents[2] / "docs" / "baseline-captura-centro.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    engine = create_engine("postgresql+psycopg://studyflow:studyflow@127.0.0.1:5433/studyflow_clinical")
    with Session(engine) as session:
        session.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        job = session.execute(
            text(
                """
                SELECT id, alcance, estado, progreso_pct, participantes_procesados, visitas_procesadas,
                       capturas_nuevas, capturas_actualizadas, capturas_sin_cambio, errores,
                       iniciado_en, finalizado_en, creado_en
                FROM sincronizacion_historica
                WHERE centro_id = 7 AND alcance = 'centro'
                ORDER BY id DESC LIMIT 1
                """
            )
        ).mappings().one()

        filas = session.execute(
            text(
                """
                SELECT id, protocolo, participante, visita_origen, variable, toma, valor, origen_id
                FROM medicion_historica
                WHERE centro_id = 7 AND coalesce(fuente, 'alpha') NOT IN ('demo', 'test')
                """
            )
        ).mappings().all()

        class _F:
            def __init__(self, r):
                self.id = r["id"]
                self.protocolo = r["protocolo"]
                self.participante = r["participante"]
                self.visita_origen = r["visita_origen"]
                self.variable = r["variable"]
                self.toma = r["toma"]
                self.valor = r["valor"]
                self.origen_id = r["origen_id"]
                self.importado_en = None

        elegidas, conflictos = dedupe_mediciones_lectura([_F(r) for r in filas])
        por_proto = {}
        for f in elegidas:
            b = por_proto.setdefault(f.protocolo, {"mediciones": 0, "participantes": set(), "visitas": set()})
            b["mediciones"] += 1
            b["participantes"].add(f.participante)
            b["visitas"].add(str(f.visita_origen))

        duracion = None
        if job["iniciado_en"] and job["finalizado_en"]:
            duracion = (job["finalizado_en"] - job["iniciado_en"]).total_seconds()

        informe = {
            "verificado_en": datetime.now(timezone.utc).isoformat(),
            "sincronizacion": dict(job),
            "tiempo_total_segundos": duracion,
            "antes": baseline,
            "despues": {
                "filas_fisicas": len(filas),
                "mediciones_logicas": len(elegidas),
                "conflictos_identidad": len(conflictos),
                "por_protocolo": {
                    k: {
                        "mediciones": v["mediciones"],
                        "participantes": len(v["participantes"]),
                        "visitas": len(v["visitas"]),
                    }
                    for k, v in sorted(por_proto.items())
                },
            },
            "delta_filas_fisicas": len(filas) - baseline["filas_fisicas"],
            "delta_mediciones_logicas": len(elegidas) - baseline["mediciones_logicas"],
        }
        out = Path(__file__).resolve().parents[2] / "docs" / "informe-post-captura-centro.json"
        out.write_text(json.dumps(informe, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(json.dumps(informe, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
