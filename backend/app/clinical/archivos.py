"""Control del documento en papel. No hay archivo ni repositorio externo."""

from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Adjunto, EventoAuditoria, VisitaEjecucion


def registrar_papel(
    session: Session,
    visita: VisitaEjecucion,
    usuario_id: int,
    clave: str,
    recibido: bool,
    fecha: date | None,
    verificado: bool,
    observaciones: str,
    fila: int = 0,
) -> Adjunto:
    if visita.estado != "borrador":
        raise HTTPException(status_code=409, detail="la visita ya no admite el control documental")
    orden = _campo_de_archivo(visita, clave)
    if orden is None:
        raise HTTPException(status_code=422, detail="el campo no es un documento")
    ahora = datetime.now(timezone.utc)
    fila_db = session.scalar(select(Adjunto).where(Adjunto.visita_id == visita.id, Adjunto.clave_campo == clave, Adjunto.fila == fila))
    if fila_db is None:
        fila_db = Adjunto(
            centro_id=visita.centro_id,
            visita_id=visita.id,
            participante_id=visita.participante_id,
            nombre=clave,
            clave_campo=clave,
            formulario_orden=orden,
            fila=fila,
            activo=False,
            creado_en=ahora,
            creado_por=usuario_id,
        )
        session.add(fila_db)
    fila_db.recibido = bool(recibido)
    fila_db.fecha_documento = fecha
    fila_db.verificado = bool(verificado)
    fila_db.observaciones = observaciones or None
    fila_db.responsable_id = usuario_id
    session.flush()
    session.add(
        EventoAuditoria(
            entidad="control_papel",
            entidad_id=str(fila_db.id),
            accion="control",
            ocurrido_en=ahora,
            actor_id=usuario_id,
            centro_id=visita.centro_id,
            despues={"visita_id": visita.id, "recibido": fila_db.recibido, "verificado": fila_db.verificado},
        )
    )
    return fila_db


def _campo_de_archivo(visita: VisitaEjecucion, clave: str) -> int | None:
    for formulario in visita.definicion.get("formularios") or []:
        for campo in _planos(formulario.get("campos") or []):
            if campo.get("clave") == clave and campo.get("tipo") == "FileUploadField":
                return formulario.get("orden")
    return None


def _planos(campos: list) -> list[dict]:
    salida = []
    for campo in campos:
        salida.append(campo)
        salida.extend(_planos(campo.get("campos") or []))
    return salida
