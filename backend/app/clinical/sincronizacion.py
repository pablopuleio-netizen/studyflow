"""Sincronización histórica compartida: paciente / protocolo / centro.

La extensión con sesión Alpha autorizada ejecuta la lectura; el backend solo
persiste estado, cola e importaciones. Sin sesión Alpha no se simula éxito.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import MedicionHistorica, Protocolo, SincronizacionHistorica
from .protocolo_identidad import resolver_protocolo

ESTADOS_ACTIVOS = frozenset({"pendiente", "en_curso", "pausada", "esperando_sesion", "esperando_extension"})
ESTADOS_TERMINALES = frozenset({"completada", "parcial", "interrumpida", "cancelada", "error"})
# Conectada en UI: ventana corta. Interrupción automática: mucho más holgada
# (inventarios multiprotocolo pueden tardar minutos entre posts de progreso).
HEARTBEAT_SEGUNDOS = 90
HEARTBEAT_INTERRUPCION_SEGUNDOS = 30 * 60


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _activa_en_centro(
    session: Session,
    centro_id: int,
    *,
    excluir_id: int | None = None,
) -> SincronizacionHistorica | None:
    """Una sola sincronización activa por centro (cancelada/completada no bloquean)."""
    q = select(SincronizacionHistorica).where(
        SincronizacionHistorica.centro_id == centro_id,
        SincronizacionHistorica.estado.in_(list(ESTADOS_ACTIVOS)),
    )
    if excluir_id is not None:
        q = q.where(SincronizacionHistorica.id != excluir_id)
    return session.scalar(q.order_by(SincronizacionHistorica.creado_en.desc()).limit(1))


def _activa_mismo_alcance(
    session: Session,
    centro_id: int,
    alcance: str,
    protocolo: str | None,
    participante: str | None,
    *,
    excluir_id: int | None = None,
) -> SincronizacionHistorica | None:
    del alcance, protocolo, participante
    return _activa_en_centro(session, centro_id, excluir_id=excluir_id)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _heartbeat_stale(job: SincronizacionHistorica, ahora: datetime, *, segundos: int | None = None) -> bool:
    hb = _aware(job.extension_heartbeat)
    if hb is None:
        return True
    limite = segundos if segundos is not None else HEARTBEAT_SEGUNDOS
    return (ahora - hb) > timedelta(seconds=limite)


def _heartbeat_muerto(job: SincronizacionHistorica, ahora: datetime) -> bool:
    """Solo entonces se marca interrumpida (no en cada poll de UI)."""
    return _heartbeat_stale(job, ahora, segundos=HEARTBEAT_INTERRUPCION_SEGUNDOS)


def _detalle(job: SincronizacionHistorica) -> dict:
    return dict(job.detalle or {})


def _pct_protocolos(detalle: dict) -> int:
    total = int(detalle.get("protocolos_totales") or 0)
    hechos = len(detalle.get("protocolos_completados") or [])
    if total <= 0:
        return 0
    return max(0, min(99, int(100 * hechos / total)))


def _pct_visita_actual(detalle: dict) -> int | None:
    total = detalle.get("visitas_inventariadas_actual")
    hechas = detalle.get("visitas_procesadas_actual")
    if total is None:
        return None
    total_i = int(total or 0)
    if total_i <= 0:
        return 0
    return max(0, min(100, int(100 * int(hechas or 0) / total_i)))


def _codigo_canonico_alpha(session: Session, centro_id: int, alpha_id: str, etiqueta: str = "") -> tuple[str, str, bool]:
    """Devuelve (codigo_persistido, etiqueta_alpha, vinculado)."""
    aid = str(alpha_id or "").strip()
    etiq = str(etiqueta or "").strip()
    if not aid:
        return (etiq or "desconocido"), etiq, False
    res = resolver_protocolo(session, centro_id, aid)
    if res.protocolo_id is not None:
        return res.codigo_canonico, etiq or res.etiqueta_recibida, True
    # Sin fila Protocolo: pendiente de vinculación, clave estable = Alpha ID.
    return aid, etiq or f"Alpha {aid}", False


def serializar(job: SincronizacionHistorica, *, extension_conectada: bool | None = None) -> dict:
    hb = _aware(job.extension_heartbeat)
    conectada = extension_conectada
    if conectada is None and hb is not None:
        conectada = (_ahora() - hb) <= timedelta(seconds=HEARTBEAT_SEGUNDOS)
    det = _detalle(job)
    inici = _aware(job.iniciado_en)
    ahora = _ahora()
    transcurrido = int((ahora - inici).total_seconds()) if inici and job.estado in ESTADOS_ACTIVOS else None
    if job.finalizado_en and inici:
        transcurrido = int((_aware(job.finalizado_en) - inici).total_seconds())
    protocolos_totales = int(det.get("protocolos_totales") or 0)
    protocolos_hechos = [str(x) for x in (det.get("protocolos_completados") or [])]
    pct = job.progreso_pct
    if job.estado in ESTADOS_ACTIVOS:
        pct = _pct_protocolos(det)
    elif job.estado in {"completada"}:
        pct = 100
    return {
        "id": job.id,
        "alcance": job.alcance,
        "protocolo": job.protocolo,
        "participante": job.participante,
        "estado": job.estado,
        "motivo_bloqueo": job.motivo_bloqueo,
        "extension": {
            "conectada": bool(conectada),
            "heartbeat": hb.isoformat() if hb else None,
            "ventana_segundos": HEARTBEAT_SEGUNDOS,
            "heartbeat_stale": _heartbeat_stale(job, ahora) if job.estado in ESTADOS_ACTIVOS else False,
        },
        "progreso": {
            "pct": pct,
            "participantes_procesados": job.participantes_procesados,
            "visitas_procesadas": job.visitas_procesadas,
            "capturas_nuevas": job.capturas_nuevas,
            "capturas_actualizadas": job.capturas_actualizadas,
            "capturas_sin_cambio": job.capturas_sin_cambio,
            "errores": job.errores,
            "total_estimado": job.total_estimado,
            "cursor_participante": job.cursor_participante,
            "cursor_visita": job.cursor_visita,
            "protocolos_completados": len(protocolos_hechos),
            "protocolos_totales": protocolos_totales or None,
            "protocolo_alpha_actual": det.get("protocolo_alpha_actual"),
            "protocolo_codigo_actual": det.get("protocolo_codigo_actual"),
            "protocolo_etiqueta_actual": det.get("protocolo_etiqueta_actual"),
            "visitas_procesadas_actual": det.get("visitas_procesadas_actual"),
            "visitas_inventariadas_actual": det.get("visitas_inventariadas_actual"),
            "pct_protocolo_actual": _pct_visita_actual(det),
            "participantes_unicos": (
                det.get("participantes_unicos_n")
                or job.participantes_procesados
                or len({str(x).split("|")[1] for x in (det.get("visitas_hechas") or []) if str(x).count("|") >= 2})
            ),
            "visitas_unicas": (
                det.get("visitas_unicas_n")
                or job.visitas_procesadas
                or len(det.get("visitas_hechas") or [])
            ),
            "protocolos_pendientes": det.get("protocolos_pendientes") or [],
            "tiempo_transcurrido_seg": transcurrido,
        },
        "cancelar": job.cancelar,
        "creado_en": job.creado_en.isoformat() if job.creado_en else None,
        "iniciado_en": job.iniciado_en.isoformat() if job.iniciado_en else None,
        "actualizado_en": job.actualizado_en.isoformat() if job.actualizado_en else None,
        "finalizado_en": job.finalizado_en.isoformat() if job.finalizado_en else None,
        "ultima_exitosa_en": job.ultima_exitosa_en.isoformat() if job.ultima_exitosa_en else None,
        "inventario_consulta_id": job.inventario_consulta_id,
        "detalle": det,
    }


def iniciar(
    session: Session,
    centro_id: int,
    *,
    alcance: str,
    protocolo: str = "",
    participante: str = "",
    usuario_id: int | None = None,
    ahora: datetime | None = None,
) -> dict:
    ahora = ahora or _ahora()
    alcance = str(alcance or "").strip().casefold()
    if alcance not in {"paciente", "protocolo", "centro"}:
        raise ValueError("alcance debe ser paciente, protocolo o centro")
    proto = protocolo.strip() or None
    part = participante.strip() or None
    if alcance == "paciente" and (not proto or not part):
        raise ValueError("alcance paciente requiere protocolo y participante")
    if alcance == "protocolo" and not proto:
        raise ValueError("alcance protocolo requiere protocolo")
    if proto:
        proto = resolver_protocolo(session, centro_id, proto).codigo_canonico

    existente = _activa_en_centro(session, centro_id)
    if existente is not None:
        return {
            "ok": False,
            "motivo": "sincronizacion_activa",
            "mensaje": (
                "Ya hay una sincronización activa en este centro "
                f"({existente.alcance}"
                f"{' · ' + existente.protocolo if existente.protocolo else ''}"
                f"{' · ' + existente.participante if existente.participante else ''}). "
                "Cancelala o esperá a que termine antes de iniciar otra."
            ),
            "sincronizacion": serializar(existente),
        }

    job = SincronizacionHistorica(
        centro_id=centro_id,
        alcance=alcance,
        protocolo=proto,
        participante=part,
        estado="esperando_extension",
        motivo_bloqueo="Se requiere extensión con sesión Alpha autorizada.",
        creado_en=ahora,
        actualizado_en=ahora,
        usuario_id=usuario_id,
        detalle={
            "concurrencia": "secuencial",
            "backoff_429": True,
            "protocolos_completados": [],
            "visitas_hechas": [],
            "participantes_unicos": [],
            "visitas_unicas": [],
        },
    )
    session.add(job)
    session.flush()
    return {"ok": True, "sincronizacion": serializar(job, extension_conectada=False)}


def cancelar(session: Session, centro_id: int, sync_id: int, ahora: datetime | None = None) -> dict:
    ahora = ahora or _ahora()
    job = session.get(SincronizacionHistorica, sync_id)
    if job is None or job.centro_id != centro_id:
        raise ValueError("sincronizacion_inexistente")
    job.cancelar = True
    if job.estado in ESTADOS_ACTIVOS:
        job.estado = "cancelada"
        job.finalizado_en = ahora
        job.motivo_bloqueo = "Cancelada por el usuario."
    job.actualizado_en = ahora
    session.flush()
    return serializar(job)


def reanudar(session: Session, centro_id: int, sync_id: int, ahora: datetime | None = None) -> dict:
    ahora = ahora or _ahora()
    job = session.get(SincronizacionHistorica, sync_id)
    if job is None or job.centro_id != centro_id:
        raise ValueError("sincronizacion_inexistente")
    if job.estado == "en_curso" and _heartbeat_stale(job, ahora):
        pass
    elif job.estado in {"parcial", "interrumpida"}:
        pass
    elif job.estado not in {"pausada", "cancelada", "error", "esperando_sesion"}:
        raise ValueError("no_reanudable")
    otra = _activa_en_centro(session, centro_id, excluir_id=job.id)
    if otra is not None:
        raise ValueError("sincronizacion_activa")
    job.cancelar = False
    job.estado = "esperando_extension"
    job.motivo_bloqueo = "Reanudación pendiente de extensión con sesión Alpha."
    job.finalizado_en = None
    job.progreso_pct = _pct_protocolos(_detalle(job))
    job.actualizado_en = ahora
    session.flush()
    return serializar(job)


def heartbeat_extension(session: Session, centro_id: int, ahora: datetime | None = None) -> dict:
    ahora = ahora or _ahora()
    pendientes = list(
        session.scalars(
            select(SincronizacionHistorica)
            .where(
                SincronizacionHistorica.centro_id == centro_id,
                SincronizacionHistorica.estado.in_(list(ESTADOS_ACTIVOS)),
            )
            .order_by(SincronizacionHistorica.creado_en.asc())
        )
    )
    for job in pendientes:
        job.extension_heartbeat = ahora
        if job.estado == "esperando_extension":
            job.estado = "pendiente"
            job.motivo_bloqueo = None
        job.actualizado_en = ahora
    session.flush()
    return {
        "extension_conectada": True,
        "heartbeat": ahora.isoformat(),
        "pendientes": [serializar(j, extension_conectada=True) for j in pendientes],
    }


def tomar_trabajo(session: Session, centro_id: int, ahora: datetime | None = None) -> dict | None:
    """Toma pendiente/pausada o recupera en_curso huérfano / parcial-interrumpida.

    No crea un trabajo nuevo: reanuda el existente desde checkpoints en detalle.
    """
    ahora = ahora or _ahora()
    candidatos = list(
        session.scalars(
            select(SincronizacionHistorica)
            .where(
                SincronizacionHistorica.centro_id == centro_id,
                SincronizacionHistorica.cancelar.is_(False),
                SincronizacionHistorica.estado.in_(
                    ["pendiente", "pausada", "en_curso", "esperando_extension", "esperando_sesion"]
                ),
            )
            .order_by(SincronizacionHistorica.creado_en.asc())
        )
    )
    job = None
    for cand in candidatos:
        if cand.estado in {"pendiente", "pausada", "esperando_extension", "esperando_sesion"}:
            job = cand
            break
        if cand.estado == "en_curso" and _heartbeat_muerto(cand, ahora):
            job = cand
            break
    # No retomar interrumpida/parcial/cancelada aquí: eso exige Reanudar explícito
    # en StudyFlow. Evita ejecución automática hacia Alpha al abrir la extensión.
    if job is None:
        return None
    job.cancelar = False
    job.estado = "en_curso"
    job.iniciado_en = job.iniciado_en or ahora
    job.finalizado_en = None
    job.extension_heartbeat = ahora
    job.motivo_bloqueo = None
    job.progreso_pct = _pct_protocolos(_detalle(job))
    job.actualizado_en = ahora
    session.flush()
    return serializar(job, extension_conectada=True)


def _merge_unicos(lista: list, nuevos: list) -> list:
    vistos = []
    for item in list(lista or []) + list(nuevos or []):
        texto = str(item or "").strip()
        if texto and texto not in vistos:
            vistos.append(texto)
    return vistos[-20000:]


def actualizar_progreso(session: Session, centro_id: int, sync_id: int, payload: dict, ahora: datetime | None = None) -> dict:
    ahora = ahora or _ahora()
    job = session.get(SincronizacionHistorica, sync_id)
    if job is None or job.centro_id != centro_id:
        raise ValueError("sincronizacion_inexistente")
    if job.cancelar:
        job.estado = "cancelada"
        job.finalizado_en = ahora
        job.motivo_bloqueo = "Cancelada por el usuario."
        job.actualizado_en = ahora
        session.flush()
        return serializar(job)

    evento = str(payload.get("evento") or "").strip().casefold()
    if evento in {"401", "sesion_perdida"}:
        job.estado = "esperando_sesion"
        job.motivo_bloqueo = "Sesión Alpha no autorizada o expirada (401). Renovar sesión."
        job.errores += int(payload.get("errores") or 1)
        job.actualizado_en = ahora
        session.flush()
        return serializar(job, extension_conectada=True)
    if evento == "429":
        job.estado = "pausada"
        job.motivo_bloqueo = "Límite Alpha (429). Backoff aplicado; reanudar luego."
        job.detalle = {**_detalle(job), "ultimo_429": ahora.isoformat(), "backoff_seg": payload.get("backoff_seg")}
        job.actualizado_en = ahora
        session.flush()
        return serializar(job, extension_conectada=True)
    if evento == "sin_sesion":
        job.estado = "esperando_sesion"
        job.motivo_bloqueo = str(payload.get("motivo") or "No hay sesión Alpha disponible en la extensión.")
        job.actualizado_en = ahora
        session.flush()
        return serializar(job, extension_conectada=False)
    if evento == "interrumpida":
        job.estado = "interrumpida"
        job.motivo_bloqueo = str(payload.get("motivo") or "Sincronización interrumpida.")[:200]
        job.finalizado_en = ahora
        job.actualizado_en = ahora
        session.flush()
        return serializar(job)

    job.extension_heartbeat = ahora
    detalle = _detalle(job)

    if payload.get("protocolos_totales") is not None:
        detalle["protocolos_totales"] = int(payload["protocolos_totales"])
        job.total_estimado = int(payload["protocolos_totales"])

    proto_alpha = str(payload.get("protocolo_alpha_id") or detalle.get("protocolo_alpha_actual") or "").strip()
    etiqueta = str(payload.get("protocolo_etiqueta_alpha") or detalle.get("protocolo_etiqueta_actual") or "").strip()
    if proto_alpha:
        codigo, etiq, vinculado = _codigo_canonico_alpha(session, centro_id, proto_alpha, etiqueta)
        detalle["protocolo_alpha_actual"] = proto_alpha
        detalle["protocolo_codigo_actual"] = codigo
        detalle["protocolo_etiqueta_actual"] = etiq
        detalle["protocolo_vinculado"] = vinculado
        if proto_alpha.isdigit() and codigo:
            from .catalogo_alpha import registrar as registrar_catalogo

            registrar_catalogo(
                session,
                centro_id,
                codigo=codigo,
                alpha_id=proto_alpha,
                etiqueta=etiq or str(payload.get("protocolo_etiqueta_alpha") or ""),
            )

    if payload.get("visitas_inventariadas_actual") is not None:
        detalle["visitas_inventariadas_actual"] = int(payload["visitas_inventariadas_actual"])
    if payload.get("visitas_procesadas_actual") is not None:
        detalle["visitas_procesadas_actual"] = int(payload["visitas_procesadas_actual"])

    # Unicos acumulados (no sobrescribir entre protocolos).
    if payload.get("participante_unico"):
        detalle["participantes_unicos"] = _merge_unicos(
            detalle.get("participantes_unicos") or [], [payload.get("participante_unico")]
        )
    if payload.get("visita_unica"):
        detalle["visitas_unicas"] = _merge_unicos(
            detalle.get("visitas_unicas") or [], [payload.get("visita_unica")]
        )
    if payload.get("participantes_unicos_add"):
        detalle["participantes_unicos"] = _merge_unicos(
            detalle.get("participantes_unicos") or [], list(payload.get("participantes_unicos_add") or [])
        )
    if payload.get("visitas_unicas_add"):
        detalle["visitas_unicas"] = _merge_unicos(
            detalle.get("visitas_unicas") or [], list(payload.get("visitas_unicas_add") or [])
        )

    detalle["participantes_unicos_n"] = len(detalle.get("participantes_unicos") or [])
    detalle["visitas_unicas_n"] = len(detalle.get("visitas_unicas") or [])
    # Contadores únicos son la fuente de verdad cuando hay datos; si no, no pisar
    # checkpoints previos ni payloads legacy (extensión 0.9.5).
    if detalle["participantes_unicos_n"]:
        job.participantes_procesados = max(job.participantes_procesados, int(detalle["participantes_unicos_n"]))
    elif payload.get("participantes_procesados") is not None:
        job.participantes_procesados = max(
            job.participantes_procesados, int(payload.get("participantes_procesados") or 0)
        )
    if detalle["visitas_unicas_n"]:
        job.visitas_procesadas = max(job.visitas_procesadas, int(detalle["visitas_unicas_n"]))
    elif payload.get("visitas_procesadas") is not None:
        job.visitas_procesadas = max(job.visitas_procesadas, int(payload.get("visitas_procesadas") or 0))
    # Reconstruir unicos desde visitas_hechas si el runner no envía add_* (0.9.5 / resume).
    if not detalle.get("visitas_unicas") and detalle.get("visitas_hechas"):
        detalle["visitas_unicas"] = _merge_unicos([], list(detalle.get("visitas_hechas") or []))
        detalle["visitas_unicas_n"] = len(detalle["visitas_unicas"])
        job.visitas_procesadas = max(job.visitas_procesadas, detalle["visitas_unicas_n"])
        parts = []
        for clave in detalle["visitas_unicas"]:
            bits = str(clave).split("|")
            if len(bits) >= 2 and bits[1]:
                parts.append(bits[1])
        detalle["participantes_unicos"] = _merge_unicos(detalle.get("participantes_unicos") or [], parts)
        detalle["participantes_unicos_n"] = len(detalle["participantes_unicos"])
        job.participantes_procesados = max(job.participantes_procesados, detalle["participantes_unicos_n"])

    job.capturas_nuevas += int(payload.get("capturas_nuevas") or 0)
    job.capturas_actualizadas += int(payload.get("capturas_actualizadas") or 0)
    job.capturas_sin_cambio += int(payload.get("capturas_sin_cambio") or 0)
    job.errores += int(payload.get("errores") or 0)

    job.cursor_participante = payload.get("cursor_participante", job.cursor_participante)
    job.cursor_visita = payload.get("cursor_visita", job.cursor_visita)

    if job.cursor_participante and job.cursor_visita and proto_alpha:
        clave = "|".join([proto_alpha, str(job.cursor_participante), str(job.cursor_visita)])
        hechas = [str(x) for x in (detalle.get("visitas_hechas") or [])]
        if clave not in hechas:
            hechas.append(clave)
            detalle["visitas_hechas"] = hechas[-8000:]

    if payload.get("protocolo_completado"):
        hechos = [str(x) for x in (detalle.get("protocolos_completados") or [])]
        pid = str(payload.get("protocolo_completado"))
        if pid not in hechos:
            hechos.append(pid)
        detalle["protocolos_completados"] = hechos
        detalle["visitas_procesadas_actual"] = detalle.get("visitas_inventariadas_actual")

    if payload.get("protocolos_pendientes") is not None:
        detalle["protocolos_pendientes"] = [str(x) for x in (payload.get("protocolos_pendientes") or [])]

    if payload.get("inventario_consulta_id") is not None:
        job.inventario_consulta_id = int(payload["inventario_consulta_id"])

    # % solo por protocolos completados / totales; nunca 100 hasta evento terminal.
    if evento in {"completada", "ok", "exito"}:
        job.estado = "completada"
        job.progreso_pct = 100
        job.finalizado_en = ahora
        job.ultima_exitosa_en = ahora
        job.motivo_bloqueo = None
        detalle["protocolos_pendientes"] = []
    elif evento == "parcial":
        job.estado = "parcial"
        job.progreso_pct = _pct_protocolos(detalle)
        job.finalizado_en = ahora
        job.motivo_bloqueo = str(payload.get("motivo") or "Alcance parcial: quedaron protocolos o visitas pendientes.")[:200]
    elif evento == "error":
        job.estado = "error"
        job.motivo_bloqueo = str(payload.get("motivo") or "error_sincronizacion")[:200]
        job.finalizado_en = ahora
        job.progreso_pct = _pct_protocolos(detalle)
        job.errores += 1
    else:
        job.estado = "en_curso"
        job.motivo_bloqueo = None
        job.progreso_pct = _pct_protocolos(detalle)

    job.detalle = detalle
    job.actualizado_en = ahora
    session.flush()
    return serializar(job, extension_conectada=True)


def marcar_interrumpidas_stale(session: Session, centro_id: int, ahora: datetime | None = None) -> list[dict]:
    """Pasa a interrumpida solo tras silencio prolongado (no al poll de UI)."""
    ahora = ahora or _ahora()
    salidos = []
    for job in session.scalars(
        select(SincronizacionHistorica).where(
            SincronizacionHistorica.centro_id == centro_id,
            SincronizacionHistorica.estado == "en_curso",
        )
    ):
        if _heartbeat_muerto(job, ahora):
            job.estado = "interrumpida"
            job.motivo_bloqueo = (
                "Interrumpida: extensión sin actividad prolongada "
                f"(>{HEARTBEAT_INTERRUPCION_SEGUNDOS // 60} min)."
            )
            job.finalizado_en = ahora
            job.actualizado_en = ahora
            job.progreso_pct = _pct_protocolos(_detalle(job))
            salidos.append(serializar(job))
    session.flush()
    return salidos


def reclasificar_identidad_historico(session: Session, centro_id: int, sync_id: int | None = None) -> dict:
    """Reescribe códigos sponsor→Alpha ID en mediciones, sin borrar ni fusionar filas."""
    job = None
    if sync_id is not None:
        job = session.get(SincronizacionHistorica, sync_id)
    if job is None:
        job = session.scalar(
            select(SincronizacionHistorica)
            .where(SincronizacionHistorica.centro_id == centro_id)
            .order_by(SincronizacionHistorica.id.desc())
            .limit(1)
        )
    hechas = []
    if job is not None:
        hechas = [str(x) for x in ((_detalle(job).get("visitas_hechas")) or [])]

    mapa_visita: dict[tuple[str, str], str] = {}
    # Preferir claves con Alpha ID numérico; las de sponsor solo rellenan huecos.
    for clave in hechas:
        partes = clave.split("|")
        if len(partes) < 3:
            continue
        alpha_id, part, visita = partes[0], partes[1], partes[2]
        key = (part, visita)
        if alpha_id.isdigit():
            mapa_visita[key] = alpha_id
    canonicos = {p.codigo for p in session.scalars(select(Protocolo).where(Protocolo.centro_id == centro_id))}

    actualizados = 0
    por_codigo: dict[str, int] = {}
    filas = list(
        session.scalars(
            select(MedicionHistorica).where(MedicionHistorica.centro_id == centro_id)
        )
    )
    for fila in filas:
        proto = str(fila.protocolo or "")
        # Solo reclasificar etiquetas no canónicas / sponsor (no dígitos Alpha ni códigos Protocolo).
        if proto.isdigit() or proto in canonicos:
            continue
        alpha = mapa_visita.get((str(fila.participante), str(fila.visita_origen)))
        if not alpha:
            # Sin correspondencia confirmada: no adivinar 32 vs 33.
            continue
        codigo, etiq, _vinculado = _codigo_canonico_alpha(session, centro_id, alpha, proto)
        if not fila.protocolo_etiqueta_alpha or not str(fila.protocolo_etiqueta_alpha).strip():
            fila.protocolo_etiqueta_alpha = proto if proto and not proto.isdigit() else (etiq or None)
        if fila.protocolo != codigo:
            fila.protocolo = codigo
            actualizados += 1
            por_codigo[codigo] = por_codigo.get(codigo, 0) + 1
        # No reescribir origen_id (evita colisiones / fusión física).
    session.flush()
    return {"filas_actualizadas": actualizados, "por_codigo": por_codigo, "claves_mapa": len(mapa_visita)}


def estado(session: Session, centro_id: int, sync_id: int | None = None, alcance: str = "", protocolo: str = "", participante: str = "") -> dict:
    # Autodetectar interrupción por heartbeat vencido.
    marcar_interrumpidas_stale(session, centro_id)

    if sync_id:
        job = session.get(SincronizacionHistorica, sync_id)
        if job is None or job.centro_id != centro_id:
            raise ValueError("sincronizacion_inexistente")
        return serializar(job)

    activa = session.scalar(
        select(SincronizacionHistorica)
        .where(
            SincronizacionHistorica.centro_id == centro_id,
            SincronizacionHistorica.estado.in_(list(ESTADOS_ACTIVOS | {"interrumpida", "parcial"})),
        )
        .order_by(SincronizacionHistorica.actualizado_en.desc(), SincronizacionHistorica.id.desc())
        .limit(1)
    )
    if activa is not None:
        return {"sincronizacion": serializar(activa)}

    q = select(SincronizacionHistorica).where(SincronizacionHistorica.centro_id == centro_id)
    if alcance.strip():
        q = q.where(SincronizacionHistorica.alcance == alcance.strip())
    if protocolo.strip():
        canon = resolver_protocolo(session, centro_id, protocolo).codigo_canonico
        q = q.where(SincronizacionHistorica.protocolo == canon)
    if participante.strip():
        q = q.where(SincronizacionHistorica.participante == participante.strip())
    job = session.scalar(q.order_by(SincronizacionHistorica.creado_en.desc()).limit(1))
    if job is None:
        ultima_ok = session.scalar(
            select(SincronizacionHistorica)
            .where(
                SincronizacionHistorica.centro_id == centro_id,
                SincronizacionHistorica.estado == "completada",
                SincronizacionHistorica.ultima_exitosa_en.is_not(None),
            )
            .order_by(SincronizacionHistorica.ultima_exitosa_en.desc())
            .limit(1)
        )
        return {
            "sincronizacion": None,
            "ultima_exitosa_en": ultima_ok.ultima_exitosa_en.isoformat() if ultima_ok and ultima_ok.ultima_exitosa_en else None,
        }
    return {"sincronizacion": serializar(job)}
