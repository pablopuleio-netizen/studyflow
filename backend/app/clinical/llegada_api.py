from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .auditoria import roles_de
from .llegada import puede_marcar as _puede
from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro
from .llegada import PASOS, del_dia, deshacer, guardar_horario, horarios_del_dia, pasos_del_dia, puede_cubrir, registrar, registrar_paso
from .models import Usuario
from app.calendar.normalizer import PHYSICIANS

router = APIRouter(prefix="/api/clinical/llegadas", tags=["llegadas"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.get("")
def listar(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"fecha": fecha, "llegadas": del_dia(session, ctx.centro_id, _fecha(fecha))}


@router.post("")
def marcar(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    paciente = str(payload.get("paciente") or "").strip()
    nombre = str(payload.get("nombre") or "").strip()
    if not paciente or not nombre:
        raise HTTPException(status_code=400, detail="faltan paciente y nombre")
    _exigir(session, ctx, "llegada")
    return registrar(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), paciente, nombre, usuario_id=ctx.usuario_id)


@router.post("/deshacer")
def deshacer_llegada(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    paciente = str(payload.get("paciente") or "").strip()
    if not paciente:
        raise HTTPException(status_code=400, detail="falta el paciente")
    _exigir(session, ctx, "llegada")
    return deshacer(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), paciente, ctx.usuario_id)


def medicos_centro() -> list[str]:
    return [nombre for _alias, nombre in PHYSICIANS]


@router.get("/medicos")
def listar_medicos(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"medicos": medicos_centro()}


@router.get("/pasos")
def listar_pasos(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"fecha": fecha, "pasos": pasos_del_dia(session, ctx.centro_id, _fecha(fecha))}


@router.post("/pasos")
def marcar_paso(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    paso = str(payload.get("paso") or "")
    cita = str(payload.get("cita_id") or "").strip()
    if paso not in PASOS or not cita:
        raise HTTPException(status_code=400, detail="faltan la cita y el paso")
    roles = roles_de(session, ctx.centro_id, ctx.usuario_id)
    usuario = session.get(Usuario, ctx.usuario_id)
    cubre_a = str(payload.get("cubre_a") or "").strip()
    if not _puede(roles, paso) or not puede_cubrir(roles, usuario.nombre_para_mostrar if usuario else "", cubre_a, set(medicos_centro())):
        raise HTTPException(status_code=403, detail="este rol no puede registrar ese paso")
    return registrar_paso(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), cita, paso, str(payload.get("nombre") or "").strip(), str(payload.get("etiqueta") or "").strip(), ctx.usuario_id, hora=str(payload.get("hora") or "") or None, cubre_a=cubre_a)


@router.get("/horarios")
def listar_horarios(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"fecha": fecha, "horarios": horarios_del_dia(session, ctx.centro_id, _fecha(fecha))}


@router.post("/horarios")
def guardar(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    _exigir(session, ctx, "horario")
    cita = str(payload.get("cita_id") or "").strip()
    procedimiento = str(payload.get("procedimiento") or "").strip()
    try:
        return guardar_horario(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), cita, procedimiento, str(payload.get("hora") or ""), ctx.usuario_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="hora inválida") from None


def _exigir(session: Session, ctx: ContextoCentro, operacion: str) -> None:
    if not _puede(roles_de(session, ctx.centro_id, ctx.usuario_id), operacion):
        raise HTTPException(status_code=403, detail="este rol no puede registrar ese paso")


def _fecha(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise HTTPException(status_code=400, detail="fecha inválida") from None
