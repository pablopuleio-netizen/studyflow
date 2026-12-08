"""Avisos operativos del circuito de visita. Idempotentes por clave."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AvisoCircuito

ZONA = ZoneInfo("America/Argentina/Buenos_Aires")

# Destinatario lógico → roles que lo reciben al listar
ROLES_DESTINO = {
    "medico": {"subinvestigador", "investigador", "administrador"},
    "coordinacion": {"coordinador", "administrador"},
    "laboratorio": {"laboratorio", "coordinador", "administrador"},
}

# Acción del circuito → avisos a emitir (destinatario, texto)
AVISOS_ACCION: dict[str, list[tuple[str, str]]] = {
    "llegada": [
        ("coordinacion", "Paciente recibido"),
        ("medico", "Paciente recibido"),
        ("laboratorio", "Paciente recibido"),
    ],
    "consulta_fin": [
        ("laboratorio", "Atención médica finalizada"),
        ("coordinacion", "Atención médica finalizada"),
    ],
    "laboratorio": [
        ("medico", "Laboratorio realizado"),
        ("coordinacion", "Laboratorio realizado"),
    ],
    "iwrs": [
        ("medico", "Coordinación registró el contacto con IWRS"),
    ],
    "dispensada": [
        ("coordinacion", "IP dispensado"),
    ],
    "aplicada": [
        ("coordinacion", "IP aplicado"),
    ],
}

PASO_A_ACCION = {
    "laboratorio": "laboratorio",
    "iwrs": "iwrs",
    "dispensada": "dispensada",
    "aplicada": "aplicada",
}


def emitir(
    session: Session,
    centro_id: int,
    fecha: date,
    accion: str,
    usuario_id: int,
    *,
    cita_id: str = "",
    paciente: str = "",
    nombre: str = "",
    protocolo: str = "",
    visita: str = "",
    ahora: datetime | None = None,
) -> list[dict]:
    """Crea avisos faltantes para la acción. No duplica por clave."""
    destinos = AVISOS_ACCION.get(accion) or []
    if not destinos:
        return []
    momento = ahora or datetime.now(ZONA)
    creados: list[dict] = []
    for destinatario, texto in destinos:
        clave = f"{accion}|{fecha.isoformat()}|{cita_id or paciente}|{destinatario}|{texto}"
        existente = session.scalar(
            select(AvisoCircuito).where(
                AvisoCircuito.centro_id == centro_id,
                AvisoCircuito.clave == clave,
            )
        )
        if existente is not None:
            continue
        fila = AvisoCircuito(
            centro_id=centro_id,
            fecha=fecha,
            cita_id=(cita_id or "")[:180],
            paciente=(paciente or "")[:80],
            nombre=(nombre or "")[:160],
            protocolo=(protocolo or "")[:80],
            visita=(visita or "")[:40],
            destinatario=destinatario,
            texto=texto,
            clave=clave[:220],
            accion=accion,
            usuario_id=usuario_id,
            creado_en=momento,
        )
        session.add(fila)
        session.flush()
        creados.append(_fila(fila))
    return creados


def emitir_paso(session: Session, centro_id: int, fecha: date, paso: str, usuario_id: int, **kwargs) -> list[dict]:
    accion = PASO_A_ACCION.get(paso)
    if not accion:
        return []
    return emitir(session, centro_id, fecha, accion, usuario_id, **kwargs)


def del_dia_para_roles(session: Session, centro_id: int, fecha: date, roles: set[str]) -> list[dict]:
    destinos = {destino for destino, permitidos in ROLES_DESTINO.items() if roles & permitidos}
    if not destinos:
        return []
    filas = session.scalars(
        select(AvisoCircuito)
        .where(AvisoCircuito.centro_id == centro_id, AvisoCircuito.fecha == fecha, AvisoCircuito.destinatario.in_(destinos))
        .order_by(AvisoCircuito.creado_en.desc(), AvisoCircuito.id.desc())
    )
    return [_fila(fila) for fila in filas]


def _fila(fila: AvisoCircuito) -> dict:
    return {
        "id": fila.id,
        "fecha": fila.fecha.isoformat(),
        "cita_id": fila.cita_id,
        "paciente": fila.paciente,
        "nombre": fila.nombre,
        "protocolo": fila.protocolo,
        "visita": fila.visita,
        "destinatario": fila.destinatario,
        "texto": fila.texto,
        "accion": fila.accion,
        "usuario_id": fila.usuario_id,
        "creado_en": fila.creado_en.isoformat(),
    }
