from datetime import date, datetime

from pydantic import BaseModel, Field


class RawCalendarEvent(BaseModel):
    """Evento crudo. start/end conservan la hora solo para auditoría."""

    calendar_id: str
    calendar_name: str
    event_id: str
    summary: str
    description: str = ""
    start: datetime | date
    end: datetime | date | None = None
    updated: str = ""
    audit_id: str = ""
    previous_audit_id: str = ""


class NormalizedVisit(BaseModel):
    """Visita operativa. No incluye hora ni procedimientos protocolares."""

    fecha: date
    protocolo: str
    participante_id: str
    identificador_estado: str = ""
    identificador_confirmado: bool = False
    nombre: str
    visita: str
    medico: str = Field(description="Médico operativo informado por Calendar")
    modalidad: str
    modalidad_operativa: str = "No definida"
    modalidad_protocolar: str = "Sin matriz validada"
    matriz_vinculada: bool = False
    observaciones_operativas: str
    tipo_operativo: str = ""
    motivo_cita: str = ""
    referencia_calendario: str = ""
    jornada_id: str = ""
    jornada_orden: int = 0
    raw_summary: str
    alertas: list[str]
    lista_para_imprimir: bool = False
    telefono: str = ""
    domicilio: str = ""
    remis: str = "no_informado"
