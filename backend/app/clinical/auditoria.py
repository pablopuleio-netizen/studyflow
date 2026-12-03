"""Tablero de autoría. No lee el texto de la evolución ni asigna solo."""

from datetime import date, datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .laboratorio import _rechazar_personales, vincular_correspondencia
from .models import Asignacion, Campo, CampoOperativo, CorrespondenciaUsuario, EvaluacionFicticia, EventoAuditoria, EvolucionOrigen, Formulario, HallazgoOperativo, LaboratorioOrigen, LecturaOperativa, Participante, Protocolo, ReferenciaExterna, Rol, Usuario, VisitaOperativa
from .reglas import auditar_horarios, resumir_verificacion

ROLES_CENTRO = ("coordinador", "investigador")
CONTROLES = ("incompletos", "horarios", "discrepancias", "ventana", "laboratorios")


def sesion_agenda(session: Session, centro_id: int, usuario_id: int) -> dict:
    usuario = session.get(Usuario, usuario_id)
    roles = roles_de(session, centro_id, usuario_id)
    return {
        "usuario_id": usuario_id,
        "nombre": usuario.nombre_para_mostrar if usuario else "",
        "vista_general": bool(roles & set(ROLES_CENTRO)),
        "roles": sorted(roles),
        "es_administrador": "administrador" in roles,
    }


def roles_de(session: Session, centro_id: int, usuario_id: int) -> set[str]:
    return set(
        session.scalars(
            select(Rol.codigo)
            .join(Asignacion, Asignacion.rol_id == Rol.id)
            .where(Asignacion.usuario_id == usuario_id, Asignacion.centro_id == centro_id, Asignacion.hasta.is_(None))
        )
    )


def correspondencias(session: Session, centro_id: int) -> dict:
    conteo = dict(
        session.execute(
            select(EvolucionOrigen.autor_origen, func.count())
            .where(EvolucionOrigen.centro_id == centro_id, EvolucionOrigen.sistema == "alpha")
            .group_by(EvolucionOrigen.autor_origen)
        ).all()
    )
    filas = session.scalars(select(CorrespondenciaUsuario).where(CorrespondenciaUsuario.centro_id == centro_id, CorrespondenciaUsuario.sistema == "alpha")).all()
    return {
        "autores": [
            {
                "id_externo": fila.id_externo,
                "evoluciones": int(conteo.get(fila.id_externo) or 0),
                "usuario_id": fila.usuario_id,
                "actualizado_en": fila.actualizado_en.isoformat() if fila.actualizado_en else None,
            }
            for fila in filas
        ],
        "medicos": [
            {"id": usuario.id, "nombre": usuario.nombre_para_mostrar, "rol": codigo}
            for usuario, codigo in session.execute(
                select(Usuario, Rol.codigo)
                .join(Asignacion, Asignacion.usuario_id == Usuario.id)
                .join(Rol, Rol.id == Asignacion.rol_id)
                .where(Asignacion.centro_id == centro_id, Asignacion.hasta.is_(None), Usuario.activo.is_(True))
            ).all()
        ],
    }


def guardar_correspondencia(session: Session, centro_id: int, actor_id: int, id_externo: str, usuario_id: int) -> dict:
    if not (roles_de(session, centro_id, actor_id) & set(ROLES_CENTRO)):
        raise HTTPException(status_code=403, detail="solo un coordinador o investigador puede asignar")
    fila = vincular_correspondencia(session, centro_id, actor_id, id_externo, usuario_id)
    return {"id_externo": fila.id_externo, "usuario_id": fila.usuario_id, "actualizado_en": fila.actualizado_en.isoformat() if fila.actualizado_en else None}


def historial(session: Session, centro_id: int, id_externo: str) -> list[dict]:
    salida = []
    eventos = session.scalars(
        select(EventoAuditoria).where(EventoAuditoria.centro_id == centro_id, EventoAuditoria.accion == "correspondencia").order_by(EventoAuditoria.ocurrido_en)
    ).all()
    for evento in eventos:
        despues = evento.despues or {}
        if despues.get("id_externo") != id_externo:
            continue
        salida.append({"cuando": evento.ocurrido_en.isoformat(), "actor_id": evento.actor_id, "antes": despues.get("antes"), "despues": despues.get("despues")})
    return salida


def deteccion(session: Session, centro_id: int, usuario_id: int) -> dict:
    """Lee lo ya guardado. No crea alertas ni marca un control sin datos."""
    general = bool(roles_de(session, centro_id, usuario_id) & set(ROLES_CENTRO))
    visitas = session.scalars(
        select(ReferenciaExterna.id_externo).where(
            ReferenciaExterna.centro_id == centro_id,
            ReferenciaExterna.sistema == "alpha",
            ReferenciaExterna.tipo == "visita",
        )
    ).all()
    evoluciones = session.scalars(select(EvolucionOrigen).where(EvolucionOrigen.centro_id == centro_id)).all()
    if not general:
        propias = set(
            session.scalars(
                select(CorrespondenciaUsuario.id_externo).where(
                    CorrespondenciaUsuario.centro_id == centro_id,
                    CorrespondenciaUsuario.usuario_id == usuario_id,
                )
            )
        )
        evoluciones = [fila for fila in evoluciones if fila.autor_origen in propias]
        visitas_propias = {fila.visita_externa for fila in evoluciones}
        visitas = [visita for visita in visitas if visita in visitas_propias]
    if general:
        operativas = session.scalars(select(VisitaOperativa.visita_externa).where(VisitaOperativa.centro_id == centro_id)).all()
        visitas = sorted(set(visitas) | set(operativas))
    con_evolucion = {fila.visita_externa for fila in evoluciones}
    sin_evolucion = sorted(set(visitas) - con_evolucion)
    fechas = [
        fila.visita_externa
        for fila in evoluciones
        if fila.modificado_en is not None and fila.modificado_en < fila.creado_en
    ]
    repetidas = sorted({fila.id_externo for fila in evoluciones if sum(item.id_externo == fila.id_externo for item in evoluciones) > 1})
    hay_lectura = session.scalar(select(LecturaOperativa.id).where(LecturaOperativa.centro_id == centro_id)) is not None
    alcance_visitas = set(visitas)
    def _filas(modelo, *filtros):
        if not hay_lectura or not alcance_visitas:
            return []
        return session.scalars(select(modelo).where(modelo.centro_id == centro_id, modelo.visita_externa.in_(alcance_visitas), *filtros)).all()
    labs = _filas(LaboratorioOrigen)
    vacios = _filas(CampoOperativo, CampoOperativo.clase == "obligatorio", CampoOperativo.vacio.is_(True))
    horas_vacias = _filas(CampoOperativo, CampoOperativo.clase == "horario", CampoOperativo.vacio.is_(True))
    fechas_visita = _filas(VisitaOperativa)
    confirmados = [
        {"control": "evolucion_faltante", "visitas": sin_evolucion, "estado": "error_confirmado"},
        {"control": "evolucion_duplicada", "visitas": repetidas, "estado": "error_confirmado"},
        {"control": "evolucion_fecha", "visitas": sorted(set(fechas)), "estado": "error_confirmado"},
    ]
    advertencias = [{"control": "horario_faltante", "cantidad": len(horas_vacias), "estado": "advertencia"}] if horas_vacias else []
    revision = []
    sin_datos = [{"control": "formularios", "motivo": "no hay una regla confirmada ni las respuestas", "estado": "sin_datos"}]
    if not hay_lectura:
        sin_datos.extend([
            {"control": "obligatorios", "motivo": "las respuestas de los formularios no están guardadas", "estado": "sin_datos"},
            {"control": "horarios", "motivo": "no hay horarios de procedimientos guardados", "estado": "sin_datos"},
            {"control": "ventana", "motivo": "la fecha de la visita no está guardada", "estado": "sin_datos"},
            {"control": "laboratorios", "motivo": "la referencia no guarda si el archivo fue validado", "estado": "sin_datos"},
        ])
    else:
        revision.append({"control": "laboratorios", "cantidad": sum(not fila.validado for fila in labs), "estado": "pendiente_revision", "motivo": "informado y no validado"})
        revision.append({"control": "obligatorios", "cantidad": len(vacios), "visitas": sorted({fila.visita_externa for fila in vacios}), "estado": "pendiente_revision", "motivo": "no se evaluó si una condición los oculta"})
        revision.append({"control": "ventana", "cantidad": sum(fila.fecha is not None for fila in fechas_visita), "estado": "pendiente_revision", "motivo": "no está confirmado qué representa la fecha"})
        sin_datos.append({"control": "horarios_inconsistentes", "motivo": "no hay una regla de secuencia horaria", "estado": "sin_datos"})
    return {
        "alcance": "centro" if general else "propio",
        "visitas": len(visitas),
        "con_datos": {"evoluciones": len(con_evolucion), "lectura": hay_lectura},
        "confirmados": confirmados,
        "advertencias": advertencias,
        "revision": revision,
        "no_disponibles": sin_datos,
        "hallazgos": _vista_hallazgos(session, centro_id, usuario_id, general) if hay_lectura else [],
    }


def _hallazgos(session: Session, centro_id: int, visitas: set[str]) -> list[dict]:
    if not visitas:
        return []
    fechas = {fila.visita_externa: fila.fecha for fila in session.scalars(select(VisitaOperativa).where(VisitaOperativa.centro_id == centro_id, VisitaOperativa.visita_externa.in_(visitas)))}
    filas = session.scalars(select(CampoOperativo).where(CampoOperativo.centro_id == centro_id, CampoOperativo.visita_externa.in_(visitas))).all()
    etiquetas = {clave: (titulo, etiqueta) for titulo, etiqueta, clave in session.execute(select(Formulario.titulo, Campo.etiqueta, Campo.clave_estable).join(Campo, Campo.formulario_id == Formulario.id)).all()}
    por_visita: dict[str, dict] = {}
    for fila in filas:
        if fila.clase != "horario":
            continue
        actual = por_visita.setdefault(fila.visita_externa, {"visita": fila.visita_externa, "hora": {}, "dia": {}, "fecha": fechas.get(fila.visita_externa)})
        if fila.hora:
            actual["hora"][fila.clave] = fila.hora
        if fila.dia:
            actual["dia"][fila.clave] = fila.dia
    salida = [item for item in auditar_horarios(list(por_visita.values())) if item["control"] != "horario_otro_dia"]
    for fila in filas:
        if fila.clase != "obligatorio" or not fila.vacio:
            continue
        titulo, etiqueta = etiquetas.get(fila.clave.split("#")[0], (fila.formulario, fila.clave))
        if fila.visibilidad == "oculto":
            salida.append({"estado": "descartado", "control": "obligatorio", "visita": fila.visita_externa, "formulario": titulo, "campo": etiqueta, "campos": [{"clave": fila.clave, "hora": None}], "motivo": "descartado por condición válida: ocultar si NO", "regla": "ocultar_si_no"})
            continue
        estado = {"incompleto": "error_confirmado", "indeterminado": "sin_datos"}.get(fila.visibilidad or "", "requiere_revision")
        motivo = {"incompleto": "obligatorio, visible y vacío", "indeterminado": "no se pudo evaluar la condición que lo oculta"}.get(fila.visibilidad or "", "la visibilidad todavía no se evaluó")
        salida.append({"estado": estado, "control": "obligatorio", "visita": fila.visita_externa, "formulario": titulo, "campo": etiqueta, "campos": [{"clave": fila.clave, "hora": None}], "motivo": motivo})
    return salida


def tablero(session: Session, centro_id: int, usuario_id: int) -> dict:
    general = bool(roles_de(session, centro_id, usuario_id) & set(ROLES_CENTRO))
    consulta = (
        select(EvolucionOrigen, Participante.codigo, CorrespondenciaUsuario.usuario_id)
        .join(Participante, Participante.id == EvolucionOrigen.participante_id)
        .join(
            CorrespondenciaUsuario,
            (CorrespondenciaUsuario.centro_id == EvolucionOrigen.centro_id)
            & (CorrespondenciaUsuario.sistema == EvolucionOrigen.sistema)
            & (CorrespondenciaUsuario.id_externo == EvolucionOrigen.autor_origen),
        )
        .where(EvolucionOrigen.centro_id == centro_id)
    )
    if not general:
        consulta = consulta.where(CorrespondenciaUsuario.usuario_id == usuario_id)
    filas = []
    for evolucion, codigo, medico in session.execute(consulta).all():
        filas.append(
            {
                "evolucion_id": evolucion.id_externo,
                "visita_id": evolucion.visita_externa,
                "cruce": evolucion.cruce,
                "participante": codigo,
                "creado": evolucion.creado_en.isoformat(),
                "modificado": evolucion.modificado_en.isoformat() if evolucion.modificado_en else None,
                "autor": evolucion.autor_origen,
                "usuario_id": medico,
            }
        )
    por_participante: dict[str, int] = {}
    for fila in filas:
        if fila["usuario_id"] is not None:
            por_participante[fila["participante"]] = por_participante.get(fila["participante"], 0) + 1
    pendientes = sorted({fila["visita_id"] for fila in filas if fila["usuario_id"] is None}) if general else []
    return {
        "alcance": "centro" if general else "propio",
        "evoluciones": filas,
        "por_participante": [{"participante": codigo, "evoluciones": cantidad} for codigo, cantidad in sorted(por_participante.items())],
        "visitas_pendientes": pendientes,
        "controles": {nombre: {"disponible": False, "motivo": "sin datos"} for nombre in CONTROLES},
    }


def guardar_evaluacion_ficticia(session: Session, centro_id: int, usuario_id: int, caso_id: str, juicio: str) -> dict:
    if juicio not in {"correcto", "incorrecto", "requiere_interpretacion"}:
        raise HTTPException(status_code=422, detail="el juicio no es válido")
    if not caso_id or len(caso_id) > 16:
        raise HTTPException(status_code=422, detail="el caso ficticio no es válido")
    fila = session.scalar(select(EvaluacionFicticia).where(EvaluacionFicticia.centro_id == centro_id, EvaluacionFicticia.usuario_id == usuario_id, EvaluacionFicticia.caso_id == caso_id))
    if fila is None:
        fila = EvaluacionFicticia(centro_id=centro_id, usuario_id=usuario_id, caso_id=caso_id, juicio=juicio, creado_en=datetime.now(timezone.utc))
        session.add(fila)
    else:
        fila.juicio = juicio
        fila.creado_en = datetime.now(timezone.utc)
    return {"caso_id": caso_id, "juicio": juicio}


def evaluaciones_ficticias(session: Session, centro_id: int, usuario_id: int) -> list[dict]:
    filas = session.scalars(select(EvaluacionFicticia).where(EvaluacionFicticia.centro_id == centro_id, EvaluacionFicticia.usuario_id == usuario_id))
    return [{"caso_id": fila.caso_id, "juicio": fila.juicio} for fila in filas]


def verificar_simulada(session: Session, centro_id: int, payload: dict) -> dict:
    """Aplica la verificación en memoria. No guarda respuestas ni hallazgos."""
    if payload.get("dry_run") is not True:
        raise HTTPException(status_code=409, detail="la verificación real no está autorizada")
    _rechazar_personales(payload)
    antes = len(session.new)
    visitas = []
    for item in payload.get("visitas") or []:
        visita_id = str(item.get("visita_id") or "")
        horas = {
            fila.clave: fila.hora
            for fila in session.scalars(
                select(CampoOperativo).where(
                    CampoOperativo.centro_id == centro_id,
                    CampoOperativo.visita_externa == visita_id,
                    CampoOperativo.clase == "horario",
                    CampoOperativo.hora.is_not(None),
                )
            )
        }
        dias = {}
        for clave, valor in (item.get("dias") or {}).items():
            try:
                dias[str(clave)] = date.fromisoformat(str(valor)[:10])
            except ValueError:
                continue
        fecha = None
        if item.get("fecha"):
            try:
                fecha = date.fromisoformat(str(item["fecha"])[:10])
            except ValueError:
                fecha = None
        visitas.append({"visita": visita_id, "hora": horas, "dia": dias, "fecha": fecha, "visibilidad": item.get("visibilidad") or []})
    if len(session.new) != antes:
        raise HTTPException(status_code=500, detail="la simulación intentó escribir")
    return {"solo_lectura": True, **resumir_verificacion(visitas)}


def _vista_hallazgos(session: Session, centro_id: int, usuario_id: int, general: bool) -> list[dict]:
    _materializar(session, centro_id)
    propias = _visitas_propias(session, centro_id, usuario_id) if not general else None
    filas = session.scalars(select(HallazgoOperativo).where(HallazgoOperativo.centro_id == centro_id).order_by(HallazgoOperativo.id)).all()
    salida = []
    for fila in filas:
        if propias is not None and fila.visita_externa not in propias:
            continue
        salida.append(_publico(fila))
    return salida


def _visitas_propias(session: Session, centro_id: int, usuario_id: int) -> set[str]:
    autores = set(session.scalars(select(CorrespondenciaUsuario.id_externo).where(CorrespondenciaUsuario.centro_id == centro_id, CorrespondenciaUsuario.usuario_id == usuario_id)))
    return set(session.scalars(select(EvolucionOrigen.visita_externa).where(EvolucionOrigen.centro_id == centro_id, EvolucionOrigen.autor_origen.in_(autores)))) if autores else set()


def _materializar(session: Session, centro_id: int) -> None:
    visitas = set(session.scalars(select(VisitaOperativa.visita_externa).where(VisitaOperativa.centro_id == centro_id)))
    protocolos = {fila.visita_externa: fila.protocolo_id for fila in session.scalars(select(VisitaOperativa).where(VisitaOperativa.centro_id == centro_id))}
    detectados = {}
    for item in _hallazgos(session, centro_id, visitas):
        if not item.get("visita"):
            continue
        referencia = item["campos"][0]["clave"] if item["control"] == "obligatorio" else ""
        detectados[(item["visita"], item["control"], referencia)] = item
    existentes = session.scalars(select(HallazgoOperativo).where(HallazgoOperativo.centro_id == centro_id)).all()
    vistos = set()
    ahora = datetime.now(timezone.utc)
    for fila in existentes:
        clave = (fila.visita_externa, fila.control, fila.referencia)
        vistos.add(clave)
        if clave not in detectados:
            if fila.estado in {"corregido", "descartado"}:
                continue
            _traza(session, centro_id, None, fila, "corregido", "una lectura ya no detecta el hallazgo")
            fila.estado = "corregido"
            fila.revisado_en = ahora
            continue
        item = detectados[clave]
        evidencia = {"motivo": item["motivo"], "campos": item["campos"], "formulario": item.get("formulario"), "campo": item.get("campo"), "regla": item.get("regla")}
        nuevo = "descartado" if item["estado"] == "descartado" else "pendiente" if item["estado"] == "error_confirmado" and fila.estado == "descartado" else fila.estado
        if fila.evidencia == evidencia and fila.certeza == item["estado"] and fila.estado == nuevo:
            continue
        _traza(session, centro_id, None, fila, nuevo, item["motivo"])
        fila.evidencia = evidencia
        fila.certeza = item["estado"]
        fila.estado = nuevo
        if nuevo == "descartado":
            fila.revisado_en = ahora
            fila.observacion = item["motivo"][:300]
    for clave, item in detectados.items():
        if clave in vistos:
            continue
        session.add(HallazgoOperativo(
            centro_id=centro_id,
            protocolo_id=protocolos[item["visita"]],
            visita_externa=item["visita"],
            control=item["control"],
            referencia=clave[2],
            certeza=item["estado"],
            evidencia={"motivo": item["motivo"], "campos": item["campos"], "formulario": item.get("formulario"), "campo": item.get("campo"), "regla": item.get("regla")},
            estado="descartado" if item["estado"] == "descartado" else "pendiente",
            observacion=item["motivo"][:300] if item["estado"] == "descartado" else "",
        ))


def revisar_hallazgo(session: Session, centro_id: int, usuario_id: int, hallazgo_id: int, estado: str, observacion: str) -> dict:
    if estado == "corregido":
        raise HTTPException(status_code=409, detail="corregido solo queda confirmado por una lectura que ya no lo detecta")
    if estado not in {"revisado", "justificado"}:
        raise HTTPException(status_code=422, detail="el estado debe ser revisado o justificado")
    if estado == "justificado" and not observacion.strip():
        raise HTTPException(status_code=422, detail="justificar requiere una observación")
    fila = session.get(HallazgoOperativo, hallazgo_id)
    if fila is None or fila.centro_id != centro_id:
        raise HTTPException(status_code=404, detail="el hallazgo no está en este centro")
    general = bool(roles_de(session, centro_id, usuario_id) & set(ROLES_CENTRO))
    if not general and fila.visita_externa not in _visitas_propias(session, centro_id, usuario_id):
        raise HTTPException(status_code=403, detail="el hallazgo no corresponde a una evolución de este médico")
    _traza(session, centro_id, usuario_id, fila, estado, observacion.strip())
    fila.estado = estado
    fila.revisado_por = usuario_id
    fila.revisado_en = datetime.now(timezone.utc)
    fila.observacion = observacion.strip()[:300]
    return _publico(fila)


def supervision(session: Session, centro_id: int, usuario_id: int) -> dict:
    if not (roles_de(session, centro_id, usuario_id) & set(ROLES_CENTRO)):
        raise HTTPException(status_code=403, detail="la supervisión es del investigador o del coordinador")
    _materializar(session, centro_id)
    protocolos = session.scalars(select(Protocolo).where(Protocolo.centro_id == centro_id)).all()
    salida = []
    for protocolo in protocolos:
        hallazgos = session.scalars(select(HallazgoOperativo).where(HallazgoOperativo.centro_id == centro_id, HallazgoOperativo.protocolo_id == protocolo.id)).all()
        visitas = session.scalars(select(VisitaOperativa.visita_externa).where(VisitaOperativa.centro_id == centro_id, VisitaOperativa.protocolo_id == protocolo.id)).all()
        labs = session.scalars(select(LaboratorioOrigen).where(LaboratorioOrigen.centro_id == centro_id, LaboratorioOrigen.protocolo_id == protocolo.id, LaboratorioOrigen.validado.is_(False))).all()
        por_medico: dict[str, int] = {}
        for fila in hallazgos:
            if fila.estado == "descartado":
                continue
            autores = session.execute(
                select(EvolucionOrigen.autor_origen, CorrespondenciaUsuario.usuario_id)
                .join(CorrespondenciaUsuario, (CorrespondenciaUsuario.centro_id == EvolucionOrigen.centro_id) & (CorrespondenciaUsuario.id_externo == EvolucionOrigen.autor_origen), isouter=True)
                .where(EvolucionOrigen.centro_id == centro_id, EvolucionOrigen.visita_externa == fila.visita_externa)
            ).all()
            for autor, medico in autores:
                por_medico[str(medico) if medico else "sin_asignar"] = por_medico.get(str(medico) if medico else "sin_asignar", 0) + 1
        salida.append({
            "protocolo": protocolo.codigo,
            "visitas_auditadas": len(set(visitas)),
            "pendientes": sum(fila.estado == "pendiente" for fila in hallazgos),
            "errores_confirmados": sum(fila.certeza == "error_confirmado" and fila.estado == "pendiente" for fila in hallazgos),
            "justificados": sum(fila.estado == "justificado" for fila in hallazgos),
            "laboratorios_sin_validar": len(labs),
            "por_medico": por_medico,
        })
    return {"protocolos": salida}


def historial_hallazgo(session: Session, centro_id: int, usuario_id: int, hallazgo_id: int) -> list[dict]:
    fila = session.get(HallazgoOperativo, hallazgo_id)
    general = bool(roles_de(session, centro_id, usuario_id) & set(ROLES_CENTRO))
    if fila is None or fila.centro_id != centro_id or (not general and fila.visita_externa not in _visitas_propias(session, centro_id, usuario_id)):
        raise HTTPException(status_code=404, detail="el hallazgo no está visible para este usuario")
    eventos = session.scalars(select(EventoAuditoria).where(EventoAuditoria.centro_id == centro_id, EventoAuditoria.entidad == "hallazgo_operativo", EventoAuditoria.entidad_id == str(hallazgo_id)).order_by(EventoAuditoria.ocurrido_en)).all()
    return [{"cuando": evento.ocurrido_en.isoformat(), "actor_id": evento.actor_id, "antes": evento.antes, "despues": evento.despues} for evento in eventos]


def _traza(session, centro_id, actor_id, fila, estado, observacion) -> None:
    session.add(EventoAuditoria(entidad="hallazgo_operativo", entidad_id=str(fila.id or ""), accion="revision", ocurrido_en=datetime.now(timezone.utc), actor_id=actor_id, centro_id=centro_id, antes={"estado": fila.estado}, despues={"estado": estado, "observacion": observacion}))


def _publico(fila: HallazgoOperativo) -> dict:
    return {
        "id": fila.id,
        "protocolo_id": fila.protocolo_id,
        "visita": fila.visita_externa,
        "control": fila.control,
        "certeza": fila.certeza,
        "evidencia": fila.evidencia,
        "estado": fila.estado,
        "revisado_por": fila.revisado_por,
        "revisado_en": fila.revisado_en.isoformat() if fila.revisado_en else None,
        "observacion": fila.observacion,
    }
