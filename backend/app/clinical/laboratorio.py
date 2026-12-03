"""Seguimiento de un resultado de laboratorio que permanece en Alpha.

No descarga el informe, no cierra eventos adversos y no cambia medicación.
La entrada es explícita: no hay suscripción a eventos de Alpha.
"""

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AlertaLaboratorio, Asignacion, EventoAuditoria, Evolucion, EvolucionOrigen, CorrespondenciaUsuario, Participante, Protocolo, ReferenciaExterna, Rol, SeguimientoLaboratorio, VisitaEjecucion

ROLES_ESCALAMIENTO = ("subinvestigador", "coordinador")
PLAZO = timedelta(days=7)


def incorporar(session: Session, visita: VisitaEjecucion, protocolo_id: int, informe_ref: str, recibido_en: datetime, actor_id: int | None, *, alertar: bool = True) -> SeguimientoLaboratorio:
    if not informe_ref:
        raise HTTPException(status_code=422, detail="falta la referencia del informe")
    existente = session.scalar(select(SeguimientoLaboratorio).where(SeguimientoLaboratorio.visita_id == visita.id, SeguimientoLaboratorio.informe_ref == informe_ref))
    if existente is not None:
        return existente
    medico_id = session.scalar(select(Evolucion.creado_por).where(Evolucion.visita_id == visita.id).order_by(Evolucion.creado_en.desc()))
    fila = SeguimientoLaboratorio(
        centro_id=visita.centro_id,
        participante_id=visita.participante_id,
        protocolo_id=protocolo_id,
        visita_id=visita.id,
        informe_ref=informe_ref,
        recibido_en=recibido_en,
        medico_id=medico_id,
        archivo_validado=False,
    )
    session.add(fila)
    session.flush()
    _auditar(session, fila, actor_id, "alta", {"informe_ref": informe_ref, "medico_id": medico_id})
    if medico_id is not None and alertar:
        _alertar(session, fila, medico_id, "medico")
    return fila


def marcar_archivo(session: Session, seguimiento: SeguimientoLaboratorio, validado: bool, actor_id: int) -> SeguimientoLaboratorio:
    seguimiento.archivo_validado = validado
    if validado:
        _apagar(session, seguimiento)
    elif seguimiento.revisado_en is None and seguimiento.medico_id is not None:
        _alertar(session, seguimiento, seguimiento.medico_id, "medico")
    _auditar(session, seguimiento, actor_id, "archivo", {"archivo_validado": validado})
    return seguimiento


def revisar(session: Session, seguimiento: SeguimientoLaboratorio, actor_id: int, cuando: datetime, significancia: str) -> SeguimientoLaboratorio:
    seguimiento.revisado_en = cuando
    seguimiento.revisado_por = actor_id
    seguimiento.significancia = significancia
    _apagar(session, seguimiento)
    _auditar(session, seguimiento, actor_id, "revision", {"significancia": significancia})
    return seguimiento


def referencias_de_listado(payload: dict) -> list[dict]:
    """Identificadores de un listado ya leído. No copia nombres ni documentos."""
    pacientes = (payload.get("patients") or {}).get("data") or []
    salida = []
    for fila in pacientes:
        codigo = fila.get("numberInProtocol")
        for visita in fila.get("visits") or []:
            cruce = visita.get("crossVersionId")
            if not codigo or not cruce:
                continue
            salida.append({"numberInProtocol": str(codigo), "crossVersionId": cruce, "visita_id": visita.get("id")})
    return salida


def aplicar_lectura(session: Session, visita: VisitaEjecucion, protocolo_id: int, forms: list, actor_id: int | None) -> int:
    """Aplica una respuesta ya leída de la visita ejecutada. No llama a Alpha."""
    vistos = 0
    for documento in documentos_pendientes(forms):
        fila = incorporar(session, visita, protocolo_id, documento["path"], documento["uploaded"], actor_id, alertar=not documento["validated"])
        if documento["validated"]:
            marcar_archivo(session, fila, True, actor_id or 0)
        vistos += 1
    return vistos


def documentos_pendientes(forms: list) -> list[dict]:
    salida = []
    for formulario in forms or []:
        titulo = str(formulario.get("title") or formulario.get("titulo") or "")
        if "laborat" not in titulo.lower():
            continue
        for campo in formulario.get("fields") or []:
            if campo.get("_t") != "FileUploadField":
                continue
            valor = campo.get("value")
            if not isinstance(valor, dict) or not valor.get("path") or not valor.get("uploaded"):
                continue
            salida.append({
                "path": str(valor["path"]),
                "uploaded": datetime.fromisoformat(str(valor["uploaded"])),
                "validated": valor.get("validated") is True,
            })
    return salida


_PROHIBIDOS = {"fullname", "medicalrecordnumber", "email", "given", "familyname", "identificationnumber", "filename", "cellphone", "address"}


def recibir_puente(session: Session, centro_id: int, usuario_id: int, payload: dict) -> dict:
    """Recibe lo mínimo que leyó la extensión. No llama a Alpha ni guarda nombres."""
    _rechazar_personales(payload)
    protocolo = session.scalar(select(Protocolo).where(Protocolo.centro_id == centro_id, Protocolo.codigo == str(payload.get("protocolo") or "")))
    if protocolo is None:
        raise HTTPException(status_code=404, detail="el protocolo no está en este centro")
    if payload.get("solo_clasificacion") is True and payload.get("dry_run") is not True:
        from .monitoreo import aplicar_clasificacion
        return aplicar_clasificacion(session, centro_id, payload)
    if payload.get("solo_monitoreo") is True and payload.get("dry_run") is not True:
        from .monitoreo import aplicar_monitoreo
        return aplicar_monitoreo(session, centro_id, usuario_id, payload)
    if payload.get("solo_evoluciones") is True and payload.get("dry_run") is not True:
        return sincronizar_solo_evoluciones(session, centro_id, usuario_id, payload)
    if payload.get("dry_run") is not True:
        return sincronizar_puente(session, centro_id, usuario_id, payload)
    return prevalidar(session, centro_id, payload)


def prevalidar(session: Session, centro_id: int, payload: dict) -> dict:
    """Compara el listado leído con el centro. No agrega filas."""
    _rechazar_personales(payload)
    antes = len(session.new)
    protocolo = session.scalar(select(Protocolo).where(Protocolo.centro_id == centro_id, Protocolo.codigo == str(payload.get("protocolo") or "")))
    if protocolo is None:
        raise HTTPException(status_code=404, detail="el protocolo no está en este centro")
    locales = set(session.scalars(select(Participante.codigo).where(Participante.centro_id == centro_id, Participante.protocolo_id == protocolo.id)))
    codigos = []
    discrepancias = []
    omitidas = list(payload.get("omitidas") or [])
    visitas_ref = []
    laboratorios_ref = []
    omitir_relacion = []
    cruce_por_visita = {}
    relaciones = set()
    for item in payload.get("visitas") or []:
        codigo = str(item.get("numberInProtocol") or "")
        visita_id = str(item.get("visita_id") or "")
        cruce = str(item.get("crossVersionId") or "")
        if not codigo or not visita_id or not cruce:
            omitir_relacion.append({"motivo": "sin_codigo" if not codigo else "sin_visita" if not visita_id else "sin_cross_version", "visita_id": visita_id or None})
            continue
        if visita_id in cruce_por_visita and cruce_por_visita[visita_id] != cruce:
            discrepancias.append({"motivo": "visita_con_dos_cruces", "visita_id": visita_id})
            omitir_relacion.append({"motivo": "visita_con_dos_cruces", "visita_id": visita_id})
            continue
        cruce_por_visita[visita_id] = cruce
        codigos.append(codigo)
        visitas_ref.append({"codigo": codigo, "visita_id": visita_id, "crossVersionId": cruce, "evoluciones": _evoluciones(item.get("evoluciones") or [], visita_id)})
        for laboratorio in item.get("laboratorios") or []:
            path = str(laboratorio.get("path") or "")
            if not path or not laboratorio.get("uploaded"):
                omitir_relacion.append({"motivo": "laboratorio_incompleto", "visita_id": visita_id})
                continue
            clave = (path, visita_id)
            if clave in relaciones:
                omitir_relacion.append({"motivo": "relacion_repetida_en_el_paquete", "visita_id": visita_id})
                continue
            relaciones.add(clave)
            laboratorios_ref.append({"path": path, "visita_id": visita_id, "crossVersionId": cruce, "validated": laboratorio.get("validated") is True})
    vistos = set(codigos)
    if len(session.new) != antes:
        raise HTTPException(status_code=500, detail="la prevalidación intentó escribir")
    return {
        "solo_lectura": True,
        "coincidentes": sorted(vistos & locales),
        "nuevos": sorted(vistos - locales),
        "discrepancias": discrepancias,
        "locales_fuera_del_listado": sorted(locales - vistos),
        "visitas_utilizables": len(visitas_ref),
        "visitas_omitidas": omitidas,
        "se_crearian_participantes": sorted(vistos - locales),
        "se_reutilizarian_participantes": sorted(vistos & locales),
        "referencias_visita": visitas_ref,
        "referencias_evolucion": [evo for fila in visitas_ref for evo in fila["evoluciones"]],
        "referencias_laboratorio": laboratorios_ref,
        "relaciones_omitidas": omitir_relacion,
        "alertas": 0,
        "medico": "pendiente",
    }


def _contar(visitas: list) -> dict:
    pendientes = 0
    for item in visitas:
        for laboratorio in item.get("laboratorios") or []:
            if laboratorio.get("path") and laboratorio.get("uploaded") and laboratorio.get("validated") is not True:
                pendientes += 1
    return {"paginas": 0, "participantes": len({item.get("numberInProtocol") for item in visitas if item.get("numberInProtocol")}), "visitas": len(visitas), "laboratorios_pendientes": pendientes}


def _visita_vinculada(session: Session, centro_id: int, visita_alpha) -> VisitaEjecucion | None:
    if not visita_alpha:
        return None
    ref = session.scalar(
        select(ReferenciaExterna).where(
            ReferenciaExterna.centro_id == centro_id,
            ReferenciaExterna.sistema == "alpha",
            ReferenciaExterna.tipo == "visita_local",
            ReferenciaExterna.id_externo == str(visita_alpha),
        )
    )
    if ref is None:
        return None
    visita = session.get(VisitaEjecucion, ref.entidad_id)
    if visita is None or visita.centro_id != centro_id:
        return None
    return visita


def sincronizar_solo_evoluciones(session: Session, centro_id: int, usuario_id: int, payload: dict) -> dict:
    """Graba solo la autoría. No crea participantes ni toca visitas o laboratorios."""
    protocolo = session.scalar(select(Protocolo).where(Protocolo.centro_id == centro_id, Protocolo.codigo == str(payload.get("protocolo") or "")))
    if protocolo is None:
        raise HTTPException(status_code=404, detail="el protocolo no está en este centro")
    filas = []
    for item in payload.get("visitas") or []:
        if str(item.get("visita_id") or "") == "7584":
            continue
        for evo in _evoluciones(item.get("evoluciones") or [], str(item.get("visita_id") or "")):
            evo["cruce"] = evo["cruce"] or str(item.get("crossVersionId") or "")
            evo["codigo"] = str(item.get("numberInProtocol") or "")
            filas.append(evo)
    autores = {fila["createdById"] for fila in filas}
    esperado = payload.get("esperado") or {}
    if len(filas) != int(esperado.get("evoluciones") or -1) or len(autores) != int(esperado.get("autores") or -1):
        raise HTTPException(status_code=409, detail="los conteos no coinciden con la prevalidación")
    if any(not fila["cruce"] or not fila["codigo"] for fila in filas):
        raise HTTPException(status_code=422, detail="falta el cruce o el participante")
    participantes = {}
    for codigo in {fila["codigo"] for fila in filas}:
        participante = session.scalar(select(Participante).where(Participante.centro_id == centro_id, Participante.protocolo_id == protocolo.id, Participante.codigo == codigo))
        if participante is None:
            raise HTTPException(status_code=409, detail="el participante no existe; no se creó")
        participantes[codigo] = participante
    nuevas = 0
    for fila in filas:
        if _evolucion_origen(session, centro_id, protocolo.id, participantes[fila["codigo"]].id, usuario_id, fila):
            nuevas += 1
    _auditar_puente(session, centro_id, usuario_id, "sincronizacion_evoluciones", {"evoluciones": nuevas, "autores": len(autores), "medicos_asignados": 0})
    return {"evoluciones_nuevas": nuevas, "autores": len(autores), "alertas": 0, "medicos_asignados": 0}


def sincronizar_puente(session: Session, centro_id: int, usuario_id: int, payload: dict) -> dict:
    """Graba el plan ya prevalidado en una sola transacción. No alerta ni asigna médico."""
    plan = prevalidar(session, centro_id, payload)
    if plan["discrepancias"] or any(fila["visita_id"] == "7584" for fila in plan["referencias_visita"]):
        raise HTTPException(status_code=409, detail="el paquete no coincide con la carga autorizada")
    protocolo = session.scalar(select(Protocolo).where(Protocolo.centro_id == centro_id, Protocolo.codigo == str(payload.get("protocolo") or "")))
    protegidos = {codigo: session.scalar(select(Participante.id).where(Participante.protocolo_id == protocolo.id, Participante.codigo == codigo)) for codigo in plan["locales_fuera_del_listado"]}
    creados = 0
    for codigo in plan["se_crearian_participantes"]:
        session.add(Participante(centro_id=centro_id, protocolo_id=protocolo.id, codigo=codigo, creado_en=datetime.now(timezone.utc)))
        creados += 1
    session.flush()
    for codigo, identificador in protegidos.items():
        actual = session.scalar(select(Participante.id).where(Participante.protocolo_id == protocolo.id, Participante.codigo == codigo))
        if actual != identificador:
            raise HTTPException(status_code=409, detail="la carga iba a modificar un participante existente")
    visitas_nuevas = 0
    for fila in plan["referencias_visita"]:
        participante = session.scalar(select(Participante).where(Participante.protocolo_id == protocolo.id, Participante.codigo == fila["codigo"]))
        if _referencia(session, centro_id, protocolo.id, "visita", fila["visita_id"], fila["crossVersionId"], participante.id):
            visitas_nuevas += 1
    laboratorios_nuevos = 0
    for fila in plan["referencias_laboratorio"]:
        visita = next(item for item in plan["referencias_visita"] if item["visita_id"] == fila["visita_id"])
        participante = session.scalar(select(Participante).where(Participante.protocolo_id == protocolo.id, Participante.codigo == visita["codigo"]))
        if _referencia(session, centro_id, protocolo.id, "laboratorio", fila["path"], fila["visita_id"], participante.id):
            laboratorios_nuevos += 1
    evoluciones_nuevas = 0
    for fila in plan["referencias_visita"]:
        participante = session.scalar(select(Participante).where(Participante.protocolo_id == protocolo.id, Participante.codigo == fila["codigo"]))
        for evo in fila["evoluciones"]:
            if _evolucion_origen(session, centro_id, protocolo.id, participante.id, usuario_id, evo):
                evoluciones_nuevas += 1
    if any(objeto.__class__.__name__ == "AlertaLaboratorio" for objeto in session.new):
        raise HTTPException(status_code=409, detail="la carga iba a crear una alerta")
    _auditar_puente(session, centro_id, usuario_id, "sincronizacion", {"participantes": creados, "visitas": visitas_nuevas, "laboratorios": laboratorios_nuevos, "evoluciones": evoluciones_nuevas, "alertas": 0, "medico": "pendiente"})
    return {"participantes_nuevos": creados, "referencias_visita_nuevas": visitas_nuevas, "referencias_laboratorio_nuevas": laboratorios_nuevos, "evoluciones_nuevas": evoluciones_nuevas, "alertas": 0, "medico": "pendiente"}


def _evoluciones(filas: list, visita_id: str) -> list[dict]:
    salida = []
    for fila in filas:
        if "text" in fila or "fullName" in fila:
            raise HTTPException(status_code=422, detail="el paquete trae el texto de la evolución")
        if not fila.get("id") or not fila.get("createdById") or not fila.get("created"):
            continue
        salida.append({
            "id": str(fila["id"]),
            "visita_id": str(fila.get("visitId") or visita_id),
            "cruce": str(fila.get("crossVersionId") or ""),
            "created": fila["created"],
            "createdById": str(fila["createdById"]),
            "modified": fila.get("modified"),
            "modifiedById": str(fila["modifiedById"]) if fila.get("modifiedById") else None,
        })
    return salida


def _evolucion_origen(session: Session, centro_id: int, protocolo_id: int, participante_id: int, actor_id: int, fila: dict) -> bool:
    _pendiente(session, centro_id, fila["createdById"])
    if fila.get("modifiedById"):
        _pendiente(session, centro_id, fila["modifiedById"])
    existe = session.scalar(
        select(EvolucionOrigen).where(
            EvolucionOrigen.centro_id == centro_id,
            EvolucionOrigen.sistema == "alpha",
            EvolucionOrigen.id_externo == fila["id"],
        )
    )
    creado = _instante(fila["created"])
    modificado = _instante(fila["modified"]) if fila.get("modified") else None
    if existe is None:
        session.add(
            EvolucionOrigen(
                centro_id=centro_id,
                protocolo_id=protocolo_id,
                participante_id=participante_id,
                sistema="alpha",
                id_externo=fila["id"],
                visita_externa=fila["visita_id"],
                cruce=fila.get("cruce") or "",
                creado_en=creado,
                autor_origen=fila["createdById"],
                modificado_en=modificado,
                modificado_por_origen=fila.get("modifiedById"),
            )
        )
        return True
    antes = {"autor_origen": existe.autor_origen, "modificado_por_origen": existe.modificado_por_origen}
    despues = {"autor_origen": fila["createdById"], "modificado_por_origen": fila.get("modifiedById")}
    if antes != despues:
        _auditar_puente(session, centro_id, actor_id, "autoria", {"id": fila["id"], "antes": antes, "despues": despues})
        existe.autor_origen = fila["createdById"]
        existe.modificado_por_origen = fila.get("modifiedById")
        existe.modificado_en = modificado
    return False


def _pendiente(session: Session, centro_id: int, id_externo: str) -> None:
    existe = session.scalar(
        select(CorrespondenciaUsuario).where(
            CorrespondenciaUsuario.centro_id == centro_id,
            CorrespondenciaUsuario.sistema == "alpha",
            CorrespondenciaUsuario.id_externo == id_externo,
        )
    )
    if existe is not None:
        return
    session.add(
        CorrespondenciaUsuario(
            centro_id=centro_id,
            sistema="alpha",
            id_externo=id_externo,
            usuario_id=None,
            creado_en=datetime.now(timezone.utc),
        )
    )
    session.flush()


def vincular_correspondencia(session: Session, centro_id: int, actor_id: int, id_externo: str, usuario_id: int) -> CorrespondenciaUsuario:
    asignado = session.scalar(select(Asignacion).where(Asignacion.usuario_id == usuario_id, Asignacion.centro_id == centro_id, Asignacion.hasta.is_(None)))
    if asignado is None:
        raise HTTPException(status_code=404, detail="el médico no pertenece a este centro")
    fila = session.scalar(
        select(CorrespondenciaUsuario).where(
            CorrespondenciaUsuario.centro_id == centro_id,
            CorrespondenciaUsuario.sistema == "alpha",
            CorrespondenciaUsuario.id_externo == id_externo,
        )
    )
    if fila is None:
        fila = CorrespondenciaUsuario(centro_id=centro_id, sistema="alpha", id_externo=id_externo, creado_en=datetime.now(timezone.utc))
        session.add(fila)
    antes = fila.usuario_id
    fila.usuario_id = usuario_id
    fila.actualizado_en = datetime.now(timezone.utc)
    _auditar_puente(session, centro_id, actor_id, "correspondencia", {"id_externo": id_externo, "antes": antes, "despues": usuario_id})
    return fila


def _instante(valor: str) -> datetime:
    instante = datetime.fromisoformat(str(valor))
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=timezone.utc)
    return instante


def _referencia(session: Session, centro_id: int, protocolo_id: int, tipo: str, id_externo: str, alcance: str, entidad_id: int) -> bool:
    existe = session.scalar(
        select(ReferenciaExterna).where(
            ReferenciaExterna.centro_id == centro_id,
            ReferenciaExterna.protocolo_id == protocolo_id,
            ReferenciaExterna.sistema == "alpha",
            ReferenciaExterna.tipo == tipo,
            ReferenciaExterna.id_externo == id_externo,
            ReferenciaExterna.alcance == alcance,
        )
    )
    if existe is not None:
        return False
    session.add(
        ReferenciaExterna(
            centro_id=centro_id,
            protocolo_id=protocolo_id,
            sistema="alpha",
            tipo=tipo,
            id_externo=id_externo,
            alcance=alcance,
            entidad="participante",
            entidad_id=entidad_id,
            creado_en=datetime.now(timezone.utc),
        )
    )
    return True


def _auditar_puente(session: Session, centro_id: int, usuario_id: int, accion: str, despues: dict) -> None:
    session.add(
        EventoAuditoria(
            entidad="puente_alpha",
            entidad_id=str(centro_id),
            accion=accion,
            ocurrido_en=datetime.now(timezone.utc),
            actor_id=usuario_id,
            centro_id=centro_id,
            despues=despues,
        )
    )


def _rechazar_personales(valor) -> None:
    if isinstance(valor, dict):
        for clave, contenido in valor.items():
            if clave.lower() in _PROHIBIDOS:
                raise HTTPException(status_code=422, detail="el paquete trae un dato personal")
            _rechazar_personales(contenido)
    elif isinstance(valor, list):
        for item in valor:
            _rechazar_personales(item)


def escalar(session: Session, ahora: datetime) -> int:
    creadas = 0
    pendientes = session.scalars(
        select(SeguimientoLaboratorio).where(
            SeguimientoLaboratorio.revisado_en.is_(None),
            SeguimientoLaboratorio.archivo_validado.is_(False),
            SeguimientoLaboratorio.recibido_en <= ahora - PLAZO,
        )
    ).all()
    for seguimiento in pendientes:
        for usuario_id in _coordinacion(session, seguimiento.centro_id):
            if _alertar(session, seguimiento, usuario_id, "escalamiento"):
                creadas += 1
        _auditar(session, seguimiento, None, "escalamiento", {"dias": 7})
    return creadas


def alertas_de(session: Session, centro_id: int, usuario_id: int) -> list[AlertaLaboratorio]:
    return list(
        session.scalars(
            select(AlertaLaboratorio).where(
                AlertaLaboratorio.centro_id == centro_id,
                AlertaLaboratorio.destinatario_id == usuario_id,
                AlertaLaboratorio.activa.is_(True),
            )
        ).all()
    )


def _coordinacion(session: Session, centro_id: int) -> list[int]:
    filas = session.execute(
        select(Asignacion.usuario_id)
        .join(Rol, Rol.id == Asignacion.rol_id)
        .where(Asignacion.centro_id == centro_id, Rol.codigo.in_(ROLES_ESCALAMIENTO), Asignacion.hasta.is_(None))
    ).all()
    return [fila[0] for fila in filas]


def _alertar(session: Session, seguimiento: SeguimientoLaboratorio, usuario_id: int, motivo: str) -> bool:
    previa = session.scalar(
        select(AlertaLaboratorio).where(
            AlertaLaboratorio.seguimiento_id == seguimiento.id,
            AlertaLaboratorio.destinatario_id == usuario_id,
            AlertaLaboratorio.motivo == motivo,
        )
    )
    if previa is not None:
        if not previa.activa and seguimiento.revisado_en is None and not seguimiento.archivo_validado:
            previa.activa = True
            return True
        return False
    session.add(
        AlertaLaboratorio(
            centro_id=seguimiento.centro_id,
            seguimiento_id=seguimiento.id,
            destinatario_id=usuario_id,
            motivo=motivo,
            activa=True,
            creada_en=datetime.now(timezone.utc),
        )
    )
    session.flush()
    _auditar(session, seguimiento, None, "alerta", {"destinatario_id": usuario_id, "motivo": motivo})
    return True


def _apagar(session: Session, seguimiento: SeguimientoLaboratorio) -> None:
    for alerta in session.scalars(select(AlertaLaboratorio).where(AlertaLaboratorio.seguimiento_id == seguimiento.id, AlertaLaboratorio.activa.is_(True))).all():
        alerta.activa = False


def _auditar(session: Session, seguimiento: SeguimientoLaboratorio, actor_id: int | None, accion: str, despues: dict) -> None:
    session.add(
        EventoAuditoria(
            entidad="seguimiento_laboratorio",
            entidad_id=str(seguimiento.id),
            accion=accion,
            ocurrido_en=datetime.now(timezone.utc),
            actor_id=actor_id,
            centro_id=seguimiento.centro_id,
            despues=despues,
        )
    )
