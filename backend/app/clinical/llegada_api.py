from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .auditoria import roles_de
from .avisos import del_dia_para_roles
from .llegada import puede_marcar as _puede
from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro
from .llegada import (
    FIN_ATENCION,
    INICIO_ATENCION,
    PASOS,
    cambios_horario_del_dia,
    del_dia,
    deshacer,
    deshacer_horario,
    deshacer_paso,
    guardar_horario,
    horarios_del_dia,
    pasos_del_dia,
    puede_cubrir,
    registrar,
    registrar_paso,
)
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
    citas = payload.get("citas") if isinstance(payload.get("citas"), list) else []
    return registrar(
        session,
        ctx.centro_id,
        _fecha(str(payload.get("fecha") or "")),
        paciente,
        nombre,
        usuario_id=ctx.usuario_id,
        citas=citas,
    )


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


@router.get("/avisos")
def listar_avisos(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    roles = roles_de(session, ctx.centro_id, ctx.usuario_id)
    return {"fecha": fecha, "avisos": del_dia_para_roles(session, ctx.centro_id, _fecha(fecha), roles)}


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
    return registrar_paso(
        session,
        ctx.centro_id,
        _fecha(str(payload.get("fecha") or "")),
        cita,
        paso,
        str(payload.get("nombre") or "").strip(),
        str(payload.get("etiqueta") or "").strip(),
        ctx.usuario_id,
        hora=str(payload.get("hora") or "") or None,
        cubre_a=cubre_a,
        protocolo=str(payload.get("protocolo") or "").strip(),
        visita=str(payload.get("visita") or "").strip(),
    )


@router.post("/pasos/deshacer")
def deshacer_paso_api(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    paso = str(payload.get("paso") or "")
    cita = str(payload.get("cita_id") or "").strip()
    if paso not in PASOS or not cita:
        raise HTTPException(status_code=400, detail="faltan la cita y el paso")
    roles = roles_de(session, ctx.centro_id, ctx.usuario_id)
    if not _puede(roles, paso):
        raise HTTPException(status_code=403, detail="este rol no puede deshacer ese paso")
    resultado = deshacer_paso(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), cita, paso, ctx.usuario_id)
    # Alias históricos de laboratorio/ECG (además del canónico que ya limpia deshacer_paso).
    if paso == "laboratorio":
        deshacer_horario(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), cita, "Laboratorio", ctx.usuario_id)
    if paso == "ecg":
        deshacer_horario(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), cita, "ECG", ctx.usuario_id)
    return resultado


@router.get("/horarios")
def listar_horarios(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    return {"fecha": fecha, "horarios": horarios_del_dia(session, ctx.centro_id, _fecha(fecha))}


@router.get("/horarios/cambios")
def listar_cambios(fecha: str, cita_id: str = "", session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    _exigir(session, ctx, "horario")
    return {
        "fecha": fecha,
        "cambios": cambios_horario_del_dia(session, ctx.centro_id, _fecha(fecha), cita_id.strip() or None),
    }


def _es_hito_medico(procedimiento: str) -> bool:
    if procedimiento in FIN_ATENCION or procedimiento in INICIO_ATENCION:
        return True
    bajo = procedimiento.casefold()
    return bajo.endswith(" · inicio") or bajo.endswith(" · firma") or bajo in {"fci inicio", "fci firma"}


@router.post("/horarios")
def guardar(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    cita = str(payload.get("cita_id") or "").strip()
    procedimiento = str(payload.get("procedimiento") or "").strip()
    roles = roles_de(session, ctx.centro_id, ctx.usuario_id)
    if _es_hito_medico(procedimiento):
        if not (roles & {"subinvestigador", "investigador", "administrador"}):
            raise HTTPException(status_code=403, detail="este rol no puede registrar ese horario")
    else:
        _exigir(session, ctx, "horario")
    try:
        return guardar_horario(
            session,
            ctx.centro_id,
            _fecha(str(payload.get("fecha") or "")),
            cita,
            procedimiento,
            str(payload.get("hora") or ""),
            ctx.usuario_id,
            nombre=str(payload.get("nombre") or "").strip(),
            protocolo=str(payload.get("protocolo") or "").strip(),
            visita=str(payload.get("visita") or "").strip(),
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="hora inválida") from None


@router.post("/horarios/deshacer")
def deshacer_horario_api(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    cita = str(payload.get("cita_id") or "").strip()
    procedimiento = str(payload.get("procedimiento") or "").strip()
    if not cita or not procedimiento:
        raise HTTPException(status_code=400, detail="cita y procedimiento requeridos")
    roles = roles_de(session, ctx.centro_id, ctx.usuario_id)
    if _es_hito_medico(procedimiento):
        if not (roles & {"subinvestigador", "investigador", "administrador", "coordinador"}):
            raise HTTPException(status_code=403, detail="este rol no puede deshacer ese horario")
    else:
        _exigir(session, ctx, "horario")
    return deshacer_horario(session, ctx.centro_id, _fecha(str(payload.get("fecha") or "")), cita, procedimiento, ctx.usuario_id)


def _exigir(session: Session, ctx: ContextoCentro, operacion: str) -> None:
    if not _puede(roles_de(session, ctx.centro_id, ctx.usuario_id), operacion):
        raise HTTPException(status_code=403, detail="este rol no puede registrar ese paso")


def _fecha(texto: str) -> date:
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise HTTPException(status_code=400, detail="fecha inválida") from None
