from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .archivos import registrar_papel

from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro
from .ejecucion_motor import abrir_visita, cerrar_visita, guardar_respuestas
from .models import Adjunto, CatalogoItem, CatalogoSelector, Evolucion, FilaRepetible, MatrizVersion, MatrizVisita, Participante, Protocolo, Respuesta, VisitaEjecucion

router = APIRouter(prefix="/api/clinical/ejecucion", tags=["ejecucion"])


def _centro(session: Session, ctx: ContextoCentro) -> None:
    fijar_centro(session, ctx.centro_id)


@router.get("/catalogos")
def catalogos(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    salida = {}
    for catalogo in session.scalars(select(CatalogoSelector)).all():
        items = session.scalars(select(CatalogoItem).where(CatalogoItem.catalogo_id == catalogo.id)).all()
        salida[catalogo.codigo] = [{"codigo": item.codigo, "titulo": item.titulo} for item in items]
    return salida


@router.get("/protocolos")
def protocolos(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    filas = session.scalars(select(Protocolo).where(Protocolo.centro_id == ctx.centro_id)).all()
    return [{"id": fila.id, "codigo": fila.codigo, "titulo": fila.titulo} for fila in filas]


@router.get("/protocolos/{protocolo_id}/matrices")
def matrices(protocolo_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    protocolo = session.get(Protocolo, protocolo_id)
    if protocolo is None or protocolo.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="protocolo no encontrado")
    hojas = session.scalars(select(MatrizVisita).where(MatrizVisita.protocolo_id == protocolo.id)).all()
    salida = []
    for hoja in hojas:
        versiones = session.scalars(select(MatrizVersion).where(MatrizVersion.matriz_visita_id == hoja.id)).all()
        salida.append({
            "id": hoja.id,
            "codigo_logico": hoja.codigo_logico,
            "versiones": [{"id": version.id, "numero": version.numero, "titulo": version.titulo, "estado": version.estado} for version in versiones],
        })
    return salida


@router.post("/participantes")
def crear_participante(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    protocolo = session.get(Protocolo, int(payload["protocolo_id"]))
    if protocolo is None or protocolo.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="protocolo no encontrado")
    from datetime import datetime, timezone

    fila = Participante(centro_id=ctx.centro_id, protocolo_id=protocolo.id, codigo=str(payload["codigo"]), creado_en=datetime.now(timezone.utc))
    session.add(fila)
    session.flush()
    return {"id": fila.id, "codigo": fila.codigo}


@router.post("/visitas")
def crear_visita(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    visita = abrir_visita(session, int(payload["participante_id"]), int(payload["matriz_version_id"]), ctx.usuario_id)
    if visita.centro_id != ctx.centro_id:
        raise HTTPException(status_code=403, detail="otro centro")
    return {"id": visita.id, "estado": visita.estado, "definicion": visita.definicion}


@router.get("/visitas/{visita_id}")
def leer_visita(visita_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    visita = session.get(VisitaEjecucion, visita_id)
    if visita is None or visita.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="visita no encontrada")
    respuestas = session.scalars(select(Respuesta).where(Respuesta.visita_id == visita.id)).all()
    evoluciones = session.scalars(select(Evolucion).where(Evolucion.visita_id == visita.id)).all()
    filas = session.scalars(select(FilaRepetible).where(FilaRepetible.visita_id == visita.id)).all()
    adjuntos = session.scalars(select(Adjunto).where(Adjunto.visita_id == visita.id)).all()
    return {
        "id": visita.id,
        "estado": visita.estado,
        "definicion": visita.definicion,
        "respuestas": [{"clave": item.clave_estable, "fila": item.fila, "valor": item.valor} for item in respuestas],
        "filas": [{"clave": item.clave_arreglo, "orden": item.orden} for item in filas],
        "documentos": [{"id": item.id, "clave": item.clave_campo, "fila": item.fila, "formulario": item.formulario_orden, "recibido": item.recibido, "fecha": item.fecha_documento.isoformat() if item.fecha_documento else None, "verificado": item.verificado, "observaciones": item.observaciones, "responsable_id": item.responsable_id} for item in adjuntos],
        "evoluciones": [{"id": item.id, "texto": item.texto} for item in evoluciones],
    }


@router.put("/visitas/{visita_id}/respuestas")
def guardar(visita_id: int, payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    visita = session.get(VisitaEjecucion, visita_id)
    if visita is None or visita.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="visita no encontrada")
    guardar_respuestas(session, visita_id, ctx.usuario_id, payload.get("respuestas") or [], payload.get("filas") or [])
    return {"id": visita.id, "estado": visita.estado}


@router.post("/visitas/{visita_id}/cerrar")
def cerrar(visita_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    visita = session.get(VisitaEjecucion, visita_id)
    if visita is None or visita.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="visita no encontrada")
    cerrar_visita(session, visita_id, ctx.usuario_id)
    return {"id": visita.id, "estado": visita.estado}


@router.post("/visitas/{visita_id}/evoluciones")
def evolucionar(visita_id: int, payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    visita = session.get(VisitaEjecucion, visita_id)
    if visita is None or visita.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="visita no encontrada")
    from datetime import datetime, timezone

    fila = Evolucion(centro_id=ctx.centro_id, visita_id=visita.id, texto=str(payload.get("texto") or ""), creado_en=datetime.now(timezone.utc), creado_por=ctx.usuario_id)
    session.add(fila)
    session.flush()
    return {"id": fila.id}


@router.post("/visitas/{visita_id}/documentos")
def controlar_papel(visita_id: int, payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _centro(session, ctx)
    visita = session.get(VisitaEjecucion, visita_id)
    if visita is None or visita.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="visita no encontrada")
    from datetime import date

    cruda = payload.get("fecha")
    fecha = date.fromisoformat(cruda) if cruda else None
    fila = registrar_papel(
        session,
        visita,
        ctx.usuario_id,
        str(payload.get("clave") or ""),
        payload.get("recibido") is True,
        fecha,
        payload.get("verificado") is True,
        str(payload.get("observaciones") or ""),
        int(payload.get("fila") or 0),
    )
    return {"id": fila.id, "recibido": fila.recibido, "verificado": fila.verificado, "responsable_id": fila.responsable_id}
