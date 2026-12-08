"""Motor extensible de auditoría clínica (Etapa 3). Solo datos sintéticos QA."""

from .servicio import (
    ESTADOS_REVISION,
    FUENTES_QA,
    catalogo_reglas,
    evaluar_y_materializar,
    listar_hallazgos,
    revisar_hallazgo,
    serializar_hallazgo,
)

__all__ = [
    "ESTADOS_REVISION",
    "FUENTES_QA",
    "catalogo_reglas",
    "evaluar_y_materializar",
    "listar_hallazgos",
    "revisar_hallazgo",
    "serializar_hallazgo",
]
