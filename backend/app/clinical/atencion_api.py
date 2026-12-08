from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .atencion import altura_previa, borrar, del_dia, guardar, guardar_nota, notas_del_dia
from .auditoria import roles_de
from .catalogo_sync import leer_notas_protocolo
from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro

router = APIRouter(prefix="/api/clinical/atencion", tags=["atencion"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


def _puede(session: Session, ctx: ContextoCentro) -> None:
    roles = roles_de(session, ctx.centro_id, ctx.usuario_id)
    if not roles & {"subinvestigador", "investigador", "administrador", "coordinador"}:
        raise HTTPException(status_code=403, detail="este rol no puede registrar atención médica")


def _fecha(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise HTTPException(status_code=400, detail="fecha inválida") from None


@router.get("")
def listar(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    dia = _fecha(fecha)
    return {
        "fecha": fecha,
        "mediciones": del_dia(session, ctx.centro_id, dia),
        "notas": notas_del_dia(session, ctx.centro_id, dia),
    }


@router.get("/notas-protocolo")
def listar_notas_protocolo(protocolo: str = "", session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    """Lee notas de esquema ya guardadas. Misma lectura que la cita; no escribe ni refresca Drive."""
    _centro(session, ctx)
    return {"protocolo": protocolo, "notas": leer_notas_protocolo(session, ctx.centro_id, codigo=protocolo)}


@router.get("/altura")
def leer_altura(participante: str, protocolo: str = "", session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    previa = altura_previa(session, ctx.centro_id, participante, protocolo)
    return {"altura": previa}


@router.get("/notas")
def listar_notas(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"fecha": fecha, "notas": notas_del_dia(session, ctx.centro_id, _fecha(fecha))}


@router.post("/notas")
def guardar_nota_api(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    _puede(session, ctx)
    cita = str(payload.get("cita_id") or "").strip()
    if not cita:
        raise HTTPException(status_code=400, detail="falta la cita")
    kwargs: dict = {
        "participante": str(payload.get("participante") or ""),
        "protocolo": str(payload.get("protocolo") or ""),
        "visita": str(payload.get("visita") or ""),
    }
    if "eventos_adversos" in payload:
        kwargs["eventos_adversos"] = str(payload.get("eventos_adversos") or "")
    if "med_concomitante" in payload:
        kwargs["med_concomitante"] = str(payload.get("med_concomitante") or "")
    if "detalle" in payload:
        kwargs["detalle"] = str(payload.get("detalle") or "")
    return guardar_nota(
        session,
        ctx.centro_id,
        _fecha(str(payload.get("fecha") or "")),
        cita,
        str(payload.get("texto") or ""),
        ctx.usuario_id,
        **kwargs,
    )


@router.post("")
def guardar_medicion(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    _puede(session, ctx)
    cita = str(payload.get("cita_id") or "").strip()
    variable = str(payload.get("variable") or "").strip()
    if not cita or not variable:
        raise HTTPException(status_code=400, detail="faltan cita y variable")
    try:
        return guardar(
            session,
            ctx.centro_id,
            _fecha(str(payload.get("fecha") or "")),
            cita,
            variable,
            str(payload.get("valor") or ""),
            ctx.usuario_id,
            toma=payload.get("toma"),
            hora=str(payload.get("hora") or "") or None,
            participante=str(payload.get("participante") or ""),
            protocolo=str(payload.get("protocolo") or ""),
            visita=str(payload.get("visita") or ""),
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@router.post("/borrar")
def borrar_medicion(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    _puede(session, ctx)
    cita = str(payload.get("cita_id") or "").strip()
    variable = str(payload.get("variable") or "").strip()
    if not cita or not variable:
        raise HTTPException(status_code=400, detail="faltan cita y variable")
    return borrar(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), cita, variable, payload.get("toma"))
