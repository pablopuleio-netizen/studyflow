from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .caratula import aprobar, asignaciones_cita, asignar_protocolo_cita, buscar_en_archivos, cobertura_pares, confirmar_cobertura, crear_configuracion, emitir, guia_jornada, puede_administrar, publicar, resolver, resolver_cita, secciones_operativas
from .contexto import ContextoCentro, contexto_centro, sesion_clinica
from .database import fijar_centro
from datetime import datetime, timezone

from .jornada import completar_id_extension, confirmar_jornada, jornadas_del_dia
from .models import Campo, CaratulaConfig, CaratulaEmitida, CaratulaProcedimiento, Formulario, MatrizVersion, PruebaDocumentacion, Usuario, ValidacionObservacion

router = APIRouter(prefix="/api/clinical/caratulas", tags=["caratulas"])


def _exigir(session, ctx):
    fijar_centro(session, ctx.centro_id)
    if not puede_administrar(session, ctx.centro_id, ctx.usuario_id):
        raise HTTPException(status_code=403, detail="solo un coordinador puede administrar carátulas")


@router.get("/versiones")
def versiones(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    filas = session.scalars(select(MatrizVersion).where(MatrizVersion.estado == "vigente")).all()
    salida = []
    for version in filas:
        formularios = session.scalars(select(Formulario).where(Formulario.matriz_version_id == version.id).order_by(Formulario.orden)).all()
        salida.append({
            "id": version.id,
            "titulo": version.titulo,
            "numero": version.numero,
            "formularios": [{"id": item.id, "titulo": item.titulo} for item in formularios],
        })
    return salida


@router.get("/asignaciones-cita")
def leer_asignaciones(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    return asignaciones_cita(session, ctx.centro_id, fecha)


@router.get("/jornadas")
def leer_jornadas(fecha: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    return jornadas_del_dia(session, ctx.centro_id, fecha)


@router.post("/jornadas/confirmar")
def confirmar_jornada_api(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    """Confirma que cierre W72 e inicio Extensión V1 son la misma jornada."""
    _exigir(session, ctx)
    try:
        resultado = confirmar_jornada(
            session,
            ctx.centro_id,
            ctx.usuario_id,
            str(payload.get("jornada_id") or ""),
            str(payload.get("fecha") or ""),
            str(payload.get("cita_cierre_id") or ""),
            str(payload.get("cita_inicio_id") or ""),
            str(payload.get("participante_cierre") or ""),
            str(payload.get("participante_extension") or ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    fijar_centro(session, ctx.centro_id)
    return resultado


@router.post("/jornadas/id-extension")
def completar_extension_api(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    """Completa el ID de extensión sin tocar el ID del estudio principal (cierre)."""
    _exigir(session, ctx)
    try:
        resultado = completar_id_extension(
            session,
            ctx.centro_id,
            ctx.usuario_id,
            str(payload.get("jornada_id") or ""),
            str(payload.get("participante_extension") or ""),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    fijar_centro(session, ctx.centro_id)
    return resultado


@router.post("/asignaciones-cita")
def guardar_asignacion(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    try:
        resultado = asignar_protocolo_cita(session, ctx.centro_id, ctx.usuario_id, str(payload.get("cita_id") or ""), str(payload.get("fecha") or ""), int(payload.get("protocolo_id")))
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    fijar_centro(session, ctx.centro_id)
    return resultado


@router.post("/cobertura")
def cobertura(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    return cobertura_pares(session, ctx.centro_id, payload.get("pares") or [])


@router.get("/secciones-operativas")
def secciones(protocolo: str, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    return secciones_operativas(session, ctx.centro_id, protocolo)


@router.post("/resolver-cita")
def resolver_una_cita(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    """Guarda protocolo o visita para una cita. No crea un alias global."""
    _exigir(session, ctx)
    resultado = resolver_cita(session, ctx.centro_id, ctx.usuario_id, str(payload.get("cita_id") or ""), str(payload.get("fecha") or ""), str(payload.get("codigo") or ""), str(payload.get("visita") or ""))
    session.commit()
    fijar_centro(session, ctx.centro_id)
    return resultado


@router.post("/cobertura/buscar")
def buscar(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    """Lee el catálogo ya importado. No escribe en Drive."""
    _exigir(session, ctx)
    return buscar_en_archivos(session, ctx.centro_id, str(payload.get("protocolo") or ""), str(payload.get("visita") or ""))


@router.post("/cobertura/confirmar")
def confirmar(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    try:
        resultado = confirmar_cobertura(
            session,
            ctx.centro_id,
            ctx.usuario_id,
            str(payload.get("protocolo") or ""),
            str(payload.get("visita") or ""),
            payload.get("config_id"),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    session.commit()
    fijar_centro(session, ctx.centro_id)
    return resultado


@router.post("/guias-jornada")
def guias_jornada(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    """Lee el catálogo ya importado. No escribe en Drive, Calendar ni Alpha."""
    _exigir(session, ctx)
    pares = payload.get("visitas") or []
    return [guia_jornada(session, ctx.centro_id, str(item.get("protocolo") or ""), str(item.get("visita") or "")) for item in pares]


@router.get("/configuraciones")
def configuraciones(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    filas = session.scalars(select(CaratulaConfig).where(CaratulaConfig.centro_id == ctx.centro_id)).all()
    return [{"id": item.id, "alias": item.alias, "estado": item.estado, "matriz_version_id": item.matriz_version_id} for item in filas]


@router.post("/configuraciones")
def crear(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    try:
        config = crear_configuracion(session, ctx.centro_id, payload.get("alias") or "", int(payload["matriz_version_id"]), payload.get("procedimientos") or [])
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    session.commit()
    return {"id": config.id, "estado": config.estado}


@router.get("/configuraciones/{config_id}")
def leer_config(config_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    config = session.get(CaratulaConfig, config_id)
    if config is None or config.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="la configuración no existe")
    filas = session.scalars(select(CaratulaProcedimiento).where(CaratulaProcedimiento.config_id == config.id).order_by(CaratulaProcedimiento.orden)).all()
    procedimientos = []
    for fila in filas:
        formulario = session.get(Formulario, fila.formulario_id) if fila.formulario_id else None
        campo = session.get(Campo, fila.campo_id) if fila.campo_id else None
        procedimientos.append({
            "orden": fila.orden,
            "nombre": fila.nombre,
            "condicion": fila.condicion,
            "instrucciones": fila.instrucciones,
            "fuente": fila.fuente,
            "categoria": fila.categoria,
            "formulario": formulario.titulo if formulario else None,
            "campo": campo.etiqueta if campo else None,
            "realizado": False,
        })
    return {"id": config.id, "alias": config.alias, "estado": config.estado, "matriz_version_id": config.matriz_version_id, "procedimientos": procedimientos}


@router.post("/configuraciones/{config_id}/prueba")
def crear_prueba(config_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    config = session.get(CaratulaConfig, config_id)
    if config is None or config.centro_id != ctx.centro_id or config.estado == "aprobada":
        raise HTTPException(status_code=404, detail="el borrador no está disponible para una prueba")
    version = session.get(MatrizVersion, config.matriz_version_id)
    filas = session.scalars(select(CaratulaProcedimiento).where(CaratulaProcedimiento.config_id == config.id).order_by(CaratulaProcedimiento.orden)).all()
    caratula = [{"orden": fila.orden, "nombre": fila.nombre, "realizado": False} for fila in filas]
    prueba = PruebaDocumentacion(
        centro_id=ctx.centro_id,
        config_id=config.id,
        matriz_version_id=config.matriz_version_id,
        version_etiqueta=f"{version.titulo} · versión {version.numero}" if version else "",
        participante="FICTICIO-001",
        protocolo="J2A-MC-GZVA",
        visita=config.alias,
        fecha="07/10/2026",
        medico="Médico ficticio",
        caratula=caratula,
        hoja=[fila for fila in caratula if fila["orden"] in {1, 2, 11, 12, 13, 16, 17, 18, 19, 21, 22, 23, 24}],
        estado="prueba",
        creada_en=datetime.now(timezone.utc),
    )
    session.add(prueba)
    session.commit()
    return _prueba(prueba)


@router.get("/pruebas/ultima")
def ultima_prueba(session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    fijar_centro(session, ctx.centro_id)
    prueba = session.scalar(select(PruebaDocumentacion).where(PruebaDocumentacion.centro_id == ctx.centro_id).order_by(PruebaDocumentacion.id.desc()))
    if prueba is None:
        raise HTTPException(status_code=404, detail="no hay una copia de prueba")
    return _prueba(prueba)


def _prueba(prueba: PruebaDocumentacion) -> dict:
    return {
        "id": prueba.id,
        "estado": prueba.estado,
        "aprobada": False,
        "impresion_operativa": False,
        "version": prueba.version_etiqueta,
        "matriz_version_id": prueba.matriz_version_id,
        "participante": prueba.participante,
        "protocolo": prueba.protocolo,
        "visita": prueba.visita,
        "fecha": prueba.fecha,
        "medico": prueba.medico,
        "caratula": prueba.caratula,
        "hoja": prueba.hoja,
    }


@router.post("/configuraciones/{config_id}/aprobar")
def aprobar_config(config_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    try:
        config = aprobar(session, ctx.centro_id, config_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    session.commit()
    return {"id": config.id, "estado": config.estado}


@router.post("/resolver")
def resolver_visita(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    fijar_centro(session, ctx.centro_id)
    resultado = resolver(
        session, ctx.centro_id,
        payload.get("protocolo") or "",
        payload.get("participante") or "",
        payload.get("visita") or "",
        payload.get("identificador") or "",
        payload.get("modalidad") or "",
    )
    return publicar(resultado)


@router.post("/emitir")
def emitir_caratula(payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    fijar_centro(session, ctx.centro_id)
    try:
        fila = emitir(
            session, ctx.centro_id,
            payload.get("protocolo") or "",
            payload.get("participante") or "",
            payload.get("visita") or "",
            payload.get("identificador") or "",
            payload.get("modalidad") or "",
            payload.get("medico") or "",
            payload.get("fecha") or "",
        )
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    session.commit()
    return _emitida(fila)


@router.get("/emitidas/{emitida_id}")
def leer_emitida(emitida_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    fijar_centro(session, ctx.centro_id)
    fila = session.get(CaratulaEmitida, emitida_id)
    if fila is None or fila.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="la carátula emitida no existe")
    return _emitida(fila)


HOJA = {1, 2, 11, 12, 13, 16, 17, 18, 19, 21, 22, 23, 24}
ESTADOS = {"pendiente", "revisada", "justificada"}


def _asegurar_validacion(session: Session, config: CaratulaConfig) -> None:
    existe = session.scalar(select(ValidacionObservacion.id).where(ValidacionObservacion.config_id == config.id))
    if existe is not None:
        return
    filas = session.scalars(select(CaratulaProcedimiento).where(CaratulaProcedimiento.config_id == config.id).order_by(CaratulaProcedimiento.orden)).all()
    for fila in filas:
        session.add(ValidacionObservacion(
            centro_id=config.centro_id, config_id=config.id, codigo=f"caratula-{fila.orden}", grupo="caratula",
            texto=f"{fila.orden}. {fila.nombre}", detalle=fila.instrucciones or fila.fuente, estado="pendiente",
        ))
        if fila.orden in HOJA:
            session.add(ValidacionObservacion(
                centro_id=config.centro_id, config_id=config.id, codigo=f"hoja-{fila.orden}", grupo="hoja",
                texto=f"Registro {fila.orden}. {fila.nombre}", detalle=fila.instrucciones or "", estado="pendiente",
            ))
    extras = [
        ("correspondencia-alpha", "correspondencia", "Correspondencias con campos de Alpha", "Horarios, PA, FC, antropometría, ECG y las dos preguntas de laboratorio tienen campo verificado."),
        ("correspondencia-drive", "correspondencia", "Procedimientos operativos de Drive", "Tensión promedio, relación cintura/talla, panel de laboratorio sin campo propio e IWRS quedan solo en la carátula."),
        ("condicion-fsh", "condicion", "FSH sérica", "Condición «cuando corresponda» sin regla confirmada en Alpha."),
        ("condicion-embarazo", "condicion", "Embarazo sérico", "La planilla indica IOCBP. Alpha no define esa población."),
        ("revision-pulso", "revision", "Pulso", "Alpha registra la frecuencia en cada toma y la carátula pide un solo pulso."),
        ("revision-examen", "revision", "Examen físico completo", "La planilla lo incluye en V1 y deja pendiente la nota del sponsor sobre V2."),
        ("hora-segunda", "hora", "Segunda toma de tensión", "Alpha no tiene campo de hora. Queda como observación de configuración y no entra en la hoja de trabajo."),
        ("pagina-caratula", "paginacion", "Carátula actual, una página", "Los 29 procedimientos y el bloque de pendientes, cuando se muestra, entran en una hoja A4."),
        ("pagina-hoja", "paginacion", "Hoja de trabajo", "Ocupa dos páginas A4. Las filas no se parten."),
    ]
    for codigo, grupo, texto, detalle in extras:
        session.add(ValidacionObservacion(
            centro_id=config.centro_id, config_id=config.id, codigo=codigo, grupo=grupo, texto=texto, detalle=detalle, estado="pendiente",
        ))
    session.flush()
    _asegurar_pagina_actual(session, config)


def _asegurar_pagina_actual(session: Session, config: CaratulaConfig) -> None:
    existe = session.scalar(select(ValidacionObservacion.id).where(
        ValidacionObservacion.config_id == config.id,
        ValidacionObservacion.codigo == "pagina-caratula",
    ))
    if existe is not None:
        return
    session.add(ValidacionObservacion(
        centro_id=config.centro_id, config_id=config.id, codigo="pagina-caratula", diseno="una-pagina", grupo="paginacion",
        texto="Carátula actual, una página",
        detalle="Los 29 procedimientos y el bloque de pendientes, cuando se muestra, entran en una hoja A4.",
        estado="pendiente",
    ))
    session.flush()


def _informe(filas: list[ValidacionObservacion], session: Session) -> dict:
    nombres = {}
    for fila in filas:
        if fila.revisor_id and fila.revisor_id not in nombres:
            usuario = session.get(Usuario, fila.revisor_id)
            nombres[fila.revisor_id] = usuario.nombre_para_mostrar if usuario else str(fila.revisor_id)
    def publicar_fila(fila: ValidacionObservacion) -> dict:
        return {
            "id": fila.id, "codigo": fila.codigo, "diseno": fila.diseno, "grupo": fila.grupo, "texto": fila.texto, "detalle": fila.detalle,
            "estado": fila.estado, "revisor": nombres.get(fila.revisor_id), "revisado_en": fila.revisado_en.isoformat() if fila.revisado_en else None,
        }
    publicadas = [publicar_fila(fila) for fila in filas]
    vigentes = [fila for fila in publicadas if fila["diseno"] != "dos-paginas"]
    historicas = [fila for fila in publicadas if fila["diseno"] == "dos-paginas"]
    confirmadas = [fila for fila in vigentes if fila["estado"] in {"revisada", "justificada"}]
    pendientes = [fila for fila in vigentes if fila["estado"] == "pendiente"]
    return {
        "aprobada": False, "impresion_operativa": False,
        "confirmadas": confirmadas, "pendientes": pendientes,
        "historicas": historicas, "observaciones": vigentes,
    }


@router.get("/configuraciones/{config_id}/validacion")
def leer_validacion(config_id: int, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    config = session.get(CaratulaConfig, config_id)
    if config is None or config.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="la configuración no existe")
    _asegurar_validacion(session, config)
    _asegurar_pagina_actual(session, config)
    filas = session.scalars(select(ValidacionObservacion).where(ValidacionObservacion.config_id == config.id).order_by(ValidacionObservacion.id)).all()
    return _informe(list(filas), session)


@router.post("/validacion/{observacion_id}")
def marcar_validacion(observacion_id: int, payload: dict, session: Session = Depends(sesion_clinica), ctx: ContextoCentro = Depends(contexto_centro)):
    _exigir(session, ctx)
    estado = payload.get("estado")
    if estado not in ESTADOS:
        raise HTTPException(status_code=422, detail="el estado debe ser pendiente, revisada o justificada")
    fila = session.get(ValidacionObservacion, observacion_id)
    if fila is None or fila.centro_id != ctx.centro_id:
        raise HTTPException(status_code=404, detail="la observación no existe")
    if fila.diseno == "dos-paginas":
        raise HTTPException(status_code=409, detail="la paginación de dos páginas es histórica y no se modifica")
    fila.estado = estado
    fila.revisor_id = ctx.usuario_id
    fila.revisado_en = datetime.now(timezone.utc)
    session.commit()
    return {"id": fila.id, "estado": fila.estado, "aprobada": False}


def _emitida(fila: CaratulaEmitida) -> dict:
    return {
        "id": fila.id,
        "version_etiqueta": fila.version_etiqueta,
        "matriz_version_id": fila.matriz_version_id,
        "alias": fila.alias,
        "participante": fila.participante_codigo,
        "fecha": fila.fecha,
        "modalidad": fila.modalidad,
        "medico": fila.medico,
        "lineas": fila.lineas,
    }
