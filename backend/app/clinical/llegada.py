from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .avisos import emitir, emitir_paso
from .models import EventoAuditoria, HorarioCambio, HorarioVisita, Llegada, LlegadaHistorial, PasoCita

PASOS = {
    "laboratorio": "Laboratorio realizado",
    "ecg": "ECG realizado",
    "atencion": "Atendido",
    "consulta": "Inicio de atención médica",
    "regreso": "Regresó al médico",
    "iwrs": "Contacto con IWRS",
    "aplicada": "Aplicación de IP",
    "dispensada": "Dispensación de IP",
}

# Nombre canónico en HorarioVisita / Agenda / impresión
HORARIO_POR_PASO = {
    "laboratorio": "Laboratorio realizado",
    "ecg": "ECG realizado",
    "consulta": "Inicio de atención médica",
    "iwrs": "Contacto con IWRS",
    "aplicada": "Aplicación de IP",
    "dispensada": "Dispensación de IP",
}

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
PASOS_MEDICO = {"consulta", "regreso", "aplicada", "dispensada"}
PASOS_COORDINACION = {"iwrs"}
PUESTOS = {
    "llegada": {"coordinador", "laboratorio", "recepcion", "administrador"},
    "laboratorio": {"coordinador", "laboratorio", "administrador"},
    "ecg": {"coordinador", "laboratorio", "administrador"},
    "horario": {"coordinador", "administrador"},
}


def puede_marcar(roles: set[str], paso: str) -> bool:
    if paso in PASOS_MEDICO:
        if "administrador" in roles:
            return True
        return bool(roles & {"subinvestigador", "investigador"}) and "coordinador" not in roles
    if paso == "ecg":
        # Médico lo registra en atención; Lab/Coordinación pueden marcar en su puesto.
        return bool(roles & {"subinvestigador", "investigador", "administrador", "coordinador", "laboratorio"})
    if paso in PASOS_COORDINACION:
        return bool(roles & {"coordinador", "investigador", "administrador"})
    permitidos = PUESTOS.get(paso)
    return bool(permitidos and roles & permitidos)


def puede_cubrir(roles: set[str], nombre: str, cubre_a: str, medicos: set[str]) -> bool:
    if not cubre_a or cubre_a.casefold() == nombre.casefold():
        return True
    if "administrador" in roles:
        return cubre_a in medicos
    return cubre_a in medicos and bool(roles & {"subinvestigador", "investigador"}) and "coordinador" not in roles


def registrar(
    session: Session,
    centro_id: int,
    fecha: date,
    paciente: str,
    nombre: str,
    ahora: datetime | None = None,
    usuario_id: int | None = None,
    citas: list[dict] | None = None,
) -> dict:
    momento = ahora or datetime.now(ZONA)
    existente = session.scalar(select(Llegada).where(Llegada.centro_id == centro_id, Llegada.fecha == fecha, Llegada.paciente == paciente))
    if existente is not None:
        return _fila(existente, creada=False)
    hora = momento.strftime("%H:%M")
    fila = Llegada(centro_id=centro_id, fecha=fecha, paciente=paciente, nombre=nombre, hora=hora, registrada_en=momento, usuario_id=usuario_id)
    session.add(fila)
    session.add(LlegadaHistorial(centro_id=centro_id, fecha=fecha, paciente=paciente, nombre=nombre, accion="marcada", hora=hora, usuario_id=usuario_id, ocurrido_en=momento))
    session.flush()
    uid = usuario_id or 0
    visitas = citas or [{"cita_id": "", "protocolo": "", "visita": ""}]
    for cita in visitas:
        cita_id = str(cita.get("cita_id") or "").strip()
        protocolo = str(cita.get("protocolo") or "").strip()
        visita = str(cita.get("visita") or "").strip()
        if cita_id:
            guardar_horario(session, centro_id, fecha, cita_id, "Recepción del paciente", hora, uid, momento)
        emitir(
            session,
            centro_id,
            fecha,
            "llegada",
            uid,
            cita_id=cita_id,
            paciente=paciente,
            nombre=nombre,
            protocolo=protocolo,
            visita=visita,
            ahora=momento,
        )
    return _fila(fila, creada=True)


def deshacer(session: Session, centro_id: int, fecha: date, paciente: str, usuario_id: int, ahora: datetime | None = None) -> dict:
    momento = ahora or datetime.now(ZONA)
    existente = session.scalar(select(Llegada).where(Llegada.centro_id == centro_id, Llegada.fecha == fecha, Llegada.paciente == paciente))
    if existente is None:
        return {"paciente": paciente, "deshecha": False}
    previa = session.scalar(select(LlegadaHistorial).where(LlegadaHistorial.centro_id == centro_id, LlegadaHistorial.fecha == fecha, LlegadaHistorial.paciente == paciente, LlegadaHistorial.accion == "marcada"))
    if previa is None:
        session.add(LlegadaHistorial(centro_id=centro_id, fecha=fecha, paciente=paciente, nombre=existente.nombre, accion="marcada", hora=existente.hora, usuario_id=existente.usuario_id, ocurrido_en=existente.registrada_en))
    session.add(LlegadaHistorial(centro_id=centro_id, fecha=fecha, paciente=paciente, nombre=existente.nombre, accion="deshecha", hora=momento.strftime("%H:%M"), usuario_id=usuario_id, ocurrido_en=momento))
    session.delete(existente)
    session.flush()
    return {"paciente": paciente, "deshecha": True}


def del_dia(session: Session, centro_id: int, fecha: date) -> list[dict]:
    filas = session.scalars(select(Llegada).where(Llegada.centro_id == centro_id, Llegada.fecha == fecha).order_by(Llegada.nombre))
    return [_fila(fila, creada=False) for fila in filas]


def _horario_de_procedimiento(session: Session, centro_id: int, fecha: date, cita_id: str, procedimiento: str) -> HorarioVisita | None:
    return session.scalar(
        select(HorarioVisita).where(
            HorarioVisita.centro_id == centro_id,
            HorarioVisita.fecha == fecha,
            HorarioVisita.cita_id == cita_id,
            HorarioVisita.procedimiento == procedimiento,
        )
    )


def _origen_horario(fila: HorarioVisita | None) -> str:
    if fila is None:
        return ""
    return (fila.origen or "").strip().lower()


def registrar_paso(session: Session, centro_id: int, fecha: date, cita_id: str, paso: str, nombre: str, etiqueta: str, usuario_id: int, ahora: datetime | None = None, hora: str | None = None, cubre_a: str = "", protocolo: str = "", visita: str = "") -> dict:
    if paso not in PASOS:
        raise ValueError("paso desconocido")
    momento = ahora or datetime.now(ZONA)
    existente = session.scalar(select(PasoCita).where(PasoCita.centro_id == centro_id, PasoCita.fecha == fecha, PasoCita.cita_id == cita_id, PasoCita.paso == paso))
    if existente is not None:
        return _paso(existente, creada=False)
    hora_efectiva = hora or momento.strftime("%H:%M")
    fila = PasoCita(centro_id=centro_id, fecha=fecha, cita_id=cita_id, paso=paso, nombre=nombre, etiqueta=etiqueta, hora=hora_efectiva, usuario_id=usuario_id, registrada_en=momento)
    session.add(fila)
    session.add(EventoAuditoria(entidad="paso_cita", entidad_id=cita_id[:64], accion="marca", ocurrido_en=momento, actor_id=usuario_id, centro_id=centro_id, despues={"paso": paso, "cubre_a": cubre_a, "usuario_id": usuario_id}))
    session.flush()
    resultado = _paso(fila, creada=True)
    nombre_horario = HORARIO_POR_PASO.get(paso)
    if nombre_horario:
        actual = _horario_de_procedimiento(session, centro_id, fecha, cita_id, nombre_horario)
        origen = _origen_horario(actual)
        # Manual o legado: no sobrescribir la hora al volver a marcar el paso.
        if actual is not None and origen != "paso":
            resultado["horario_preservado"] = nombre_horario
            resultado["horario_origen"] = origen or "desconocido"
        else:
            guardar_horario(
                session,
                centro_id,
                fecha,
                cita_id,
                nombre_horario,
                hora_efectiva,
                usuario_id,
                momento,
                origen="paso",
                paso_cita_id=fila.id,
            )
    emitir_paso(
        session,
        centro_id,
        fecha,
        paso,
        usuario_id,
        cita_id=cita_id,
        nombre=nombre,
        protocolo=protocolo,
        visita=visita,
        ahora=momento,
    )
    return resultado


def deshacer_paso(session: Session, centro_id: int, fecha: date, cita_id: str, paso: str, usuario_id: int, ahora: datetime | None = None) -> dict:
    if paso not in PASOS:
        raise ValueError("paso desconocido")
    momento = ahora or datetime.now(ZONA)
    existente = session.scalar(select(PasoCita).where(PasoCita.centro_id == centro_id, PasoCita.fecha == fecha, PasoCita.cita_id == cita_id, PasoCita.paso == paso))
    if existente is None:
        return {"cita_id": cita_id, "paso": paso, "deshecha": False, "hora": "", "eliminado": True}
    paso_id = existente.id
    session.add(EventoAuditoria(entidad="paso_cita", entidad_id=cita_id[:64], accion="deshacer", ocurrido_en=momento, actor_id=usuario_id, centro_id=centro_id, despues={"paso": paso, "usuario_id": usuario_id, "hora_previa": existente.hora}))
    session.delete(existente)
    session.flush()
    resultado = {"cita_id": cita_id, "paso": paso, "deshecha": True, "hora": "", "eliminado": True}
    nombre_horario = HORARIO_POR_PASO.get(paso)
    if nombre_horario:
        actual = _horario_de_procedimiento(session, centro_id, fecha, cita_id, nombre_horario)
        origen = _origen_horario(actual)
        vinculado = actual is not None and (
            origen == "paso" and (actual.paso_cita_id is None or actual.paso_cita_id == paso_id)
        )
        if vinculado:
            deshacer_horario(session, centro_id, fecha, cita_id, nombre_horario, usuario_id, momento)
            resultado["horario_limpiado"] = nombre_horario
        elif actual is not None:
            # manual o desconocido (legado): conservar
            resultado["horario_conservado"] = nombre_horario
            resultado["horario_origen"] = origen or "desconocido"
            resultado["horario"] = actual.hora
    return resultado


def pasos_del_dia(session: Session, centro_id: int, fecha: date) -> list[dict]:
    filas = session.scalars(select(PasoCita).where(PasoCita.centro_id == centro_id, PasoCita.fecha == fecha))
    return [_paso(fila, creada=False) for fila in filas]


FIN_ATENCION = {"Consulta inicial · fin", "Fin de atención médica"}
INICIO_ATENCION = {"Consulta inicial · inicio", "Inicio de atención médica", "Consulta inicial"}


def guardar_horario(
    session: Session,
    centro_id: int,
    fecha: date,
    cita_id: str,
    procedimiento: str,
    hora: str,
    usuario_id: int,
    ahora: datetime | None = None,
    *,
    emitir_aviso: bool = True,
    nombre: str = "",
    protocolo: str = "",
    visita: str = "",
    origen: str | None = None,
    paso_cita_id: int | None = None,
) -> dict:
    momento = ahora or datetime.now(ZONA)
    texto = hora.strip()
    if len(texto) != 5 or texto[2] != ":":
        raise ValueError("hora inválida")
    # Alias de editor → nombre canónico del paso IWRS.
    if procedimiento.strip().casefold() == "iwrs":
        procedimiento = HORARIO_POR_PASO["iwrs"]
    actual = _horario_de_procedimiento(session, centro_id, fecha, cita_id, procedimiento)
    era_nuevo = actual is None
    # Paso canónico: origen=paso + vínculo. Cualquier otra escritura (API / edición) → manual.
    if origen == "paso":
        origen_efectivo = "paso"
        paso_id = paso_cita_id
    else:
        origen_efectivo = "manual"
        paso_id = None
    session.add(HorarioCambio(centro_id=centro_id, fecha=fecha, cita_id=cita_id, procedimiento=procedimiento, hora=texto, usuario_id=usuario_id, cambiado_en=momento))
    if actual is None:
        actual = HorarioVisita(
            centro_id=centro_id,
            fecha=fecha,
            cita_id=cita_id,
            procedimiento=procedimiento,
            hora=texto,
            usuario_id=usuario_id,
            actualizado_en=momento,
            origen=origen_efectivo,
            paso_cita_id=paso_id,
        )
        session.add(actual)
    else:
        actual.hora = texto
        actual.usuario_id = usuario_id
        actual.actualizado_en = momento
        actual.origen = origen_efectivo
        actual.paso_cita_id = paso_id
    session.flush()
    # Solo el primer registro de fin de atención dispara avisos; una corrección no reenvía.
    if emitir_aviso and era_nuevo and procedimiento in FIN_ATENCION:
        emitir(
            session,
            centro_id,
            fecha,
            "consulta_fin",
            usuario_id,
            cita_id=cita_id,
            nombre=nombre,
            protocolo=protocolo,
            visita=visita,
            ahora=momento,
        )
    return _horario(actual)


def deshacer_horario(session: Session, centro_id: int, fecha: date, cita_id: str, procedimiento: str, usuario_id: int, ahora: datetime | None = None) -> dict:
    momento = ahora or datetime.now(ZONA)
    if procedimiento.strip().casefold() == "iwrs":
        procedimiento = HORARIO_POR_PASO["iwrs"]
    actual = _horario_de_procedimiento(session, centro_id, fecha, cita_id, procedimiento)
    session.add(HorarioCambio(centro_id=centro_id, fecha=fecha, cita_id=cita_id, procedimiento=procedimiento, hora="", usuario_id=usuario_id, cambiado_en=momento))
    if actual is not None:
        session.delete(actual)
        session.flush()
    return {"cita_id": cita_id, "procedimiento": procedimiento, "hora": "", "usuario_id": usuario_id, "eliminado": True}


def horarios_del_dia(session: Session, centro_id: int, fecha: date) -> list[dict]:
    filas = session.scalars(select(HorarioVisita).where(HorarioVisita.centro_id == centro_id, HorarioVisita.fecha == fecha))
    return [_horario(fila) for fila in filas]


def cambios_horario_del_dia(session: Session, centro_id: int, fecha: date, cita_id: str | None = None) -> list[dict]:
    consulta = select(HorarioCambio).where(HorarioCambio.centro_id == centro_id, HorarioCambio.fecha == fecha)
    if cita_id:
        consulta = consulta.where(HorarioCambio.cita_id == cita_id)
    filas = session.scalars(consulta.order_by(HorarioCambio.cambiado_en.desc(), HorarioCambio.id.desc()))
    return [
        {
            "cita_id": fila.cita_id,
            "procedimiento": fila.procedimiento,
            "hora": fila.hora,
            "usuario_id": fila.usuario_id,
            "cambiado_en": fila.cambiado_en.isoformat(),
        }
        for fila in filas
    ]


def _horario(fila: HorarioVisita) -> dict:
    return {
        "cita_id": fila.cita_id,
        "procedimiento": fila.procedimiento,
        "hora": fila.hora,
        "usuario_id": fila.usuario_id,
        "actualizado_en": fila.actualizado_en.isoformat(),
        "origen": fila.origen or None,
        "paso_cita_id": fila.paso_cita_id,
    }


def _paso(fila: PasoCita, creada: bool) -> dict:
    return {
        "id": fila.id,
        "cita_id": fila.cita_id,
        "paso": fila.paso,
        "nombre": fila.nombre,
        "etiqueta": fila.etiqueta,
        "hora": fila.hora,
        "usuario_id": fila.usuario_id,
        "aviso": f"{PASOS[fila.paso]} · {fila.hora}",
        "creada": creada,
    }


def _fila(fila: Llegada, creada: bool) -> dict:
    return {"paciente": fila.paciente, "nombre": fila.nombre, "fecha": fila.fecha.isoformat(), "hora": fila.hora, "aviso": f"Recibido · {fila.hora}", "creada": creada}
