from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import EventoAuditoria, HorarioCambio, HorarioVisita, Llegada, LlegadaHistorial, PasoCita

PASOS = {
    "laboratorio": "Pasó por Laboratorio",
    "ecg": "Pasó por ECG",
    "atencion": "Atendido",
    "consulta": "Consulta inicial realizada",
    "regreso": "Regresó al médico",
    "iwrs": "IWRS completado",
    "aplicada": "Medicación aplicada",
    "dispensada": "Medicación dispensada",
}

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
PASOS_MEDICO = {"consulta", "regreso", "aplicada", "dispensada"}
PASOS_COORDINACION = {"iwrs"}
PUESTOS = {
    "llegada": {"coordinador", "laboratorio", "administrador"},
    "laboratorio": {"coordinador", "laboratorio", "administrador"},
    "ecg": {"coordinador", "laboratorio", "administrador"},
    "horario": {"coordinador", "administrador"},
}


def puede_marcar(roles: set[str], paso: str) -> bool:
    if paso in PASOS_MEDICO:
        if "administrador" in roles:
            return True
        return bool(roles & {"subinvestigador", "investigador"}) and "coordinador" not in roles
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


def registrar(session: Session, centro_id: int, fecha: date, paciente: str, nombre: str, ahora: datetime | None = None, usuario_id: int | None = None) -> dict:
    momento = ahora or datetime.now(ZONA)
    existente = session.scalar(select(Llegada).where(Llegada.centro_id == centro_id, Llegada.fecha == fecha, Llegada.paciente == paciente))
    if existente is not None:
        return _fila(existente, creada=False)
    hora = momento.strftime("%H:%M")
    fila = Llegada(centro_id=centro_id, fecha=fecha, paciente=paciente, nombre=nombre, hora=hora, registrada_en=momento, usuario_id=usuario_id)
    session.add(fila)
    session.add(LlegadaHistorial(centro_id=centro_id, fecha=fecha, paciente=paciente, nombre=nombre, accion="marcada", hora=hora, usuario_id=usuario_id, ocurrido_en=momento))
    session.flush()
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


def registrar_paso(session: Session, centro_id: int, fecha: date, cita_id: str, paso: str, nombre: str, etiqueta: str, usuario_id: int, ahora: datetime | None = None, hora: str | None = None, cubre_a: str = "") -> dict:
    if paso not in PASOS:
        raise ValueError("paso desconocido")
    momento = ahora or datetime.now(ZONA)
    existente = session.scalar(select(PasoCita).where(PasoCita.centro_id == centro_id, PasoCita.fecha == fecha, PasoCita.cita_id == cita_id, PasoCita.paso == paso))
    if existente is not None:
        return _paso(existente, creada=False)
    fila = PasoCita(centro_id=centro_id, fecha=fecha, cita_id=cita_id, paso=paso, nombre=nombre, etiqueta=etiqueta, hora=hora or momento.strftime("%H:%M"), usuario_id=usuario_id, registrada_en=momento)
    session.add(fila)
    session.add(EventoAuditoria(entidad="paso_cita", entidad_id=cita_id[:64], accion="marca", ocurrido_en=momento, actor_id=usuario_id, centro_id=centro_id, despues={"paso": paso, "cubre_a": cubre_a, "usuario_id": usuario_id}))
    session.flush()
    return _paso(fila, creada=True)


def pasos_del_dia(session: Session, centro_id: int, fecha: date) -> list[dict]:
    filas = session.scalars(select(PasoCita).where(PasoCita.centro_id == centro_id, PasoCita.fecha == fecha))
    return [_paso(fila, creada=False) for fila in filas]


def guardar_horario(session: Session, centro_id: int, fecha: date, cita_id: str, procedimiento: str, hora: str, usuario_id: int, ahora: datetime | None = None) -> dict:
    momento = ahora or datetime.now(ZONA)
    texto = hora.strip()
    if len(texto) != 5 or texto[2] != ":":
        raise ValueError("hora inválida")
    session.add(HorarioCambio(centro_id=centro_id, fecha=fecha, cita_id=cita_id, procedimiento=procedimiento, hora=texto, usuario_id=usuario_id, cambiado_en=momento))
    actual = session.scalar(select(HorarioVisita).where(HorarioVisita.centro_id == centro_id, HorarioVisita.fecha == fecha, HorarioVisita.cita_id == cita_id, HorarioVisita.procedimiento == procedimiento))
    if actual is None:
        actual = HorarioVisita(centro_id=centro_id, fecha=fecha, cita_id=cita_id, procedimiento=procedimiento, hora=texto, usuario_id=usuario_id, actualizado_en=momento)
        session.add(actual)
    else:
        actual.hora = texto
        actual.usuario_id = usuario_id
        actual.actualizado_en = momento
    session.flush()
    return _horario(actual)


def horarios_del_dia(session: Session, centro_id: int, fecha: date) -> list[dict]:
    filas = session.scalars(select(HorarioVisita).where(HorarioVisita.centro_id == centro_id, HorarioVisita.fecha == fecha))
    return [_horario(fila) for fila in filas]


def _horario(fila: HorarioVisita) -> dict:
    return {"cita_id": fila.cita_id, "procedimiento": fila.procedimiento, "hora": fila.hora, "usuario_id": fila.usuario_id, "actualizado_en": fila.actualizado_en.isoformat()}


def _paso(fila: PasoCita, creada: bool) -> dict:
    return {"cita_id": fila.cita_id, "paso": fila.paso, "nombre": fila.nombre, "etiqueta": fila.etiqueta, "hora": fila.hora, "usuario_id": fila.usuario_id, "aviso": f"{PASOS[fila.paso]} · {fila.hora}", "creada": creada}


def _fila(fila: Llegada, creada: bool) -> dict:
    return {"paciente": fila.paciente, "nombre": fila.nombre, "fecha": fila.fecha.isoformat(), "hora": fila.hora, "aviso": f"Recepcionado · {fila.hora}", "creada": creada}
