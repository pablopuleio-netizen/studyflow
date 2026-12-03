"""Identificación temporal de desarrollo. No autentica a la persona.

Se reemplaza entera cuando exista la autenticación definitiva.
Los módulos clínicos no leen estos encabezados.
"""

import os

from fastapi import Header, HTTPException


def identidad_local(
    usuario_id: int = Header(alias="X-Usuario-Id"),
    centro_pedido: int | None = Header(default=None, alias="X-Centro-Id"),
) -> tuple[int, int | None]:
    if os.getenv("STUDYFLOW_IDENTIDAD", "local") != "local":
        raise HTTPException(status_code=503, detail="la identificación local está desactivada")
    return usuario_id, centro_pedido
