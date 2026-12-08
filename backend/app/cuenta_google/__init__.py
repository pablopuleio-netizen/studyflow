"""Vínculo de cuenta Google por usuario (Mi cuenta)."""

from .oauth import (
    CUENTA_DISTINTA,
    desconectar_cuenta,
    enlace_consentimiento,
    estado_vinculo,
    scopes_lectura_para_roles,
)

__all__ = [
    "CUENTA_DISTINTA",
    "desconectar_cuenta",
    "enlace_consentimiento",
    "estado_vinculo",
    "scopes_lectura_para_roles",
]
