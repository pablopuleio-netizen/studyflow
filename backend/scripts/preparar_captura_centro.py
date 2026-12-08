"""Baseline + cancelar syncs activos + crear trabajo alcance=centro para captura manual."""
from datetime import datetime, timezone
import json
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.clinical import sincronizacion as sync
from app.clinical.protocolo_identidad import dedupe_mediciones_lectura, resolver_protocolo


def main() -> None:
    engine = create_engine("postgresql+psycopg://studyflow:studyflow@127.0.0.1:5433/studyflow_clinical")
    ahora = datetime.now(timezone.utc)
    with Session(engine) as session:
        session.execute(text("SELECT set_config('app.centro_id', '7', true)"))

        # Cancelar cualquier sync activa previa.
        activas = session.execute(
            text(
                """
                SELECT id, alcance, protocolo, estado
                FROM sincronizacion_historica
                WHERE centro_id = 7
                  AND estado IN ('pendiente','en_curso','pausada','esperando_sesion','esperando_extension')
                ORDER BY id
                """
            )
        ).mappings().all()
        for row in activas:
            sync.cancelar(session, 7, int(row["id"]), ahora=ahora)
            print("cancelada", dict(row))

        # Baseline de cobertura clínica (sin demo/test).
        filas = session.execute(
            text(
                """
                SELECT id, protocolo, participante, visita_origen, variable, toma, valor, origen_id, fuente
                FROM medicion_historica
                WHERE centro_id = 7
                  AND coalesce(fuente, 'alpha') NOT IN ('demo', 'test')
                """
            )
        ).mappings().all()

        # Construir objetos mínimos para dedupe.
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

        objetos = [_F(r) for r in filas]
        elegidas, conflictos = dedupe_mediciones_lectura(objetos)

        por_proto = {}
        for f in elegidas:
            bucket = por_proto.setdefault(
                f.protocolo,
                {"mediciones": 0, "participantes": set(), "visitas": set()},
            )
            bucket["mediciones"] += 1
            bucket["participantes"].add(f.participante)
            bucket["visitas"].add(str(f.visita_origen))

        baseline = {
            "tomado_en": ahora.isoformat(),
            "filas_fisicas": len(filas),
            "mediciones_logicas": len(elegidas),
            "conflictos_identidad": len(conflictos),
            "por_protocolo": {
                codigo: {
                    "mediciones": data["mediciones"],
                    "participantes": len(data["participantes"]),
                    "visitas": len(data["visitas"]),
                }
                for codigo, data in sorted(por_proto.items())
            },
        }
        out = Path(__file__).resolve().parents[2] / "docs" / "baseline-captura-centro.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(baseline, ensure_ascii=False, indent=2), encoding="utf-8")
        print("baseline", out)

        creado = sync.iniciar(session, 7, alcance="centro", usuario_id=1, ahora=ahora)
        session.commit()
        print("sync", json.dumps(creado, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
