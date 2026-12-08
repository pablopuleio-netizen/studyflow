from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class Procedure(BaseModel):
    id: str
    name: str
    result_hint: str = ""
    conditional: bool = False


class Alert(BaseModel):
    level: Literal["info", "warning", "critical"]
    message: str


class Visit(BaseModel):
    id: str
    date: date
    protocol: str
    participant_id: str
    participant_name: str
    visit: str
    physician: str
    modality: Literal["Presencial", "Telefónica", "No definida"]
    status: Literal["Pendiente", "Revisada", "Lista para imprimir", "No lista para imprimir"]
    window_status: str
    calendar_source: str
    procedures: list[Procedure]
    alerts: list[Alert] = []
    identifier_status: str = ""
    operational_modality: str = "No definida"
    protocol_modality: str = "Sin matriz validada"
    matrix_linked: bool = False
    printable: bool = False
    operational_type: str = ""
    calendar_indications: list[str] = []
    visit_motivo: str = ""
    calendar_reference: str = ""
    jornada_id: str = ""
    jornada_orden: int = 0
    screening_estado: str = ""
    screening_detalle: str = ""
    screening_nacimiento: str = ""
    screening_telefono: str = ""


class CoordinationItem(BaseModel):
    participant_id: str
    participant_name: str
    protocol: str
    visit: str
    phone: str = ""
    address: str = ""
    remis: Literal["si", "no", "no_informado"] = "no_informado"
    operational_modality: str = "No definida"
    physician: str = "No definido"
    logistics_notes: str = ""
    contact_status: str = "No informado"
    operational_type: str = ""
    screening: str = ""


class DayAgenda(BaseModel):
    date: date
    visits: list[Visit]
    coordination: list[CoordinationItem] = []
    last_sync: datetime | None = None
    sync_status: str = "sin_datos"
    errors: list[str] = []
    sync_interval_minutes: int = 15


class CalendarSyncResponse(BaseModel):
    date: date
    visits: list[Visit]
    connected: bool
    message: str | None = None
    coordination: list[CoordinationItem] = []
    last_sync: datetime | None = None
    sync_status: str = "sin_datos"
    errors: list[str] = []
    sync_interval_minutes: int = 15

