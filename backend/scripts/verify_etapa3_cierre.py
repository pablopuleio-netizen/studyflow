"""Verificaciones de cierre Etapa 3 (idempotencia, revisión, 360, exclusión Alpha)."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import select, text

from app.clinical.auditoria_motor import evaluar_y_materializar, listar_hallazgos, revisar_hallazgo
from app.clinical.database import SessionLocal, fijar_centro
from app.clinical.estadisticas import paciente_360
from app.clinical.models import HallazgoClinico


def main() -> None:
    s = SessionLocal()
    try:
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        fijar_centro(s, 7)

        # 1) Idempotencia V2
        a = evaluar_y_materializar(s, 7, protocolo="QA-AUDIT-V2")
        s.commit()
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        fijar_centro(s, 7)
        b = evaluar_y_materializar(s, 7, protocolo="QA-AUDIT-V2")
        s.commit()
        print("idempotencia_v2", {"primera": a, "segunda": b})
        assert b["creados"] == 0, "segunda evaluación no debe crear hallazgos nuevos"

        # 2) Persistencia de revisión
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        fijar_centro(s, 7)
        h = s.scalar(
            select(HallazgoClinico).where(
                HallazgoClinico.protocolo == "QA-AUDIT-V2",
                HallazgoClinico.vigencia == "vigente",
                HallazgoClinico.regla_codigo == "clin.peso_delta",
            )
        )
        assert h is not None, "sin hallazgo peso_delta V2"
        hid = h.id
        antes = h.estado_revision
        out = revisar_hallazgo(s, 7, hid, estado_revision="justificado", observaciones="cierre-etapa3-qa", actor_id=1)
        s.commit()
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        fijar_centro(s, 7)
        evaluar_y_materializar(s, 7, protocolo="QA-AUDIT-V2")
        s.commit()
        s.execute(text("SELECT set_config('app.centro_id', '7', true)"))
        fijar_centro(s, 7)
        h2 = s.get(HallazgoClinico, hid)
        print(
            "revision_persistente",
            {
                "id": hid,
                "antes": antes,
                "despues_revision": out["estado_revision"],
                "tras_reevaluar": h2.estado_revision,
                "obs": h2.observaciones,
            },
        )
        assert h2.estado_revision == "justificado"
        assert h2.observaciones == "cierre-etapa3-qa"

        # 3) Paciente 360° sobre participante V2
        part = h2.participante
        ficha = paciente_360(s, 7, part, "QA-AUDIT-V2")
        print(
            "paciente_360",
            {
                "participante": part,
                "protocolo": ficha.get("protocolo"),
                "tarjetas": len(ficha.get("tarjetas") or []),
                "visitas": (ficha.get("encabezado") or {}).get("cobertura"),
                "ok": True,
            },
        )
        assert ficha.get("protocolo") == "QA-AUDIT-V2"
        assert (ficha.get("tarjetas") or []), "360 sin tarjetas"

        # 4) Alpha / reales excluidos de listado QA
        lista = listar_hallazgos(s, 7, protocolo="")
        fuentes = {h["fuente_datos"] for h in lista["hallazgos"]}
        alpha_med = s.execute(text("SELECT count(*) FROM medicion_historica WHERE fuente='alpha'")).scalar()
        alpha_hall = s.execute(
            text("SELECT count(*) FROM hallazgo_clinico WHERE fuente_datos='alpha' AND vigencia='vigente'")
        ).scalar()
        demo_legado = s.execute(
            text("SELECT count(*) FROM medicion_historica WHERE protocolo='QA-AUDIT' AND fuente='demo'")
        ).scalar()
        print(
            "exclusion_reales",
            {
                "fuentes_en_hallazgos_qa": sorted(fuentes),
                "mediciones_alpha": alpha_med,
                "hallazgos_alpha_vigentes": alpha_hall,
                "demo_qa_audit_intacto": demo_legado,
            },
        )
        assert "alpha" not in fuentes
        assert alpha_hall == 0
        assert demo_legado >= 10000

        # Restaurar estado de revisión de prueba a pendiente (no dejar basura de cierre)
        revisar_hallazgo(s, 7, hid, estado_revision="pendiente", observaciones="", actor_id=1)
        s.commit()
        print("ok cierre_etapa3_verificado")
    finally:
        s.close()


if __name__ == "__main__":
    main()
