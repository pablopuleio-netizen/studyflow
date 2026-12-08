"""Fachada de compatibilidad: Etapa 3 usa auditoria_motor (QA).

`ea_sin_cierre` retirado hasta disponer de evidencia de cierre.
La evaluación persistente y el listado de hallazgos QA viven en auditoria_motor.
Esta fachada expone un snapshot efímero solo sobre fuentes QA para Estadísticas/360
cuando el participante es sintético; no habilita Alpha en auditoría.
"""

from __future__ import annotations

from .auditoria_motor.catalogo import PARAMETROS_QA_V1
from .auditoria_motor.reglas import evaluar_todas
from .auditoria_motor.servicio import FUENTES_QA
from sqlalchemy.orm import Session


def hallazgos(
    session: Session,
    centro_id: int,
    *,
    protocolo: str = "",
    participante: str = "",
    incluir_no_clinicos: bool = False,
) -> dict:
    """Snapshot efímero sobre demo/test. Alpha no se evalúa en Etapa 3."""
    del incluir_no_clinicos  # Alpha fuera de alcance
    cands = evaluar_todas(
        session,
        centro_id,
        fuentes=FUENTES_QA,
        protocolo=protocolo,
        participante=participante,
    )
    salida = []
    for c in cands:
        salida.append(
            {
                "regla": c["regla_codigo"],
                "protocolo": c["protocolo"],
                "participante": c["participante"],
                "visita": c["visita"],
                "visita_id": c["visita_origen"],
                "certeza": "probable",
                "evidencia": {**c["evidencia"], "valores": c["valores"], "motivo": c["motivo"]},
            }
        )
    peso = PARAMETROS_QA_V1["clin.peso_delta"]
    return {
        "umbrales": {
            "peso_delta_kg": peso["delta_abs"],
            "peso_delta_pct": peso["delta_pct"],
            "nota": "umbrales orientativos QA — no requisitos clínicos",
        },
        "hallazgos": salida,
        "no_evaluables": [],
        "total": len(salida),
        "fuentes": sorted(FUENTES_QA),
    }
