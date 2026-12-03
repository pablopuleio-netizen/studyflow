"""Última agenda válida de un día. No usa la base clínica."""

import json
from datetime import date, datetime
from pathlib import Path

from ..models import CoordinationItem, DayAgenda, Visit


def agenda_path(audit_dir: Path, day: date) -> Path:
    return audit_dir / "agenda" / f"{day.isoformat()}.json"


def load_agenda(audit_dir: Path, day: date) -> DayAgenda | None:
    path = agenda_path(audit_dir, day)
    if not path.is_file():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    return DayAgenda.model_validate(payload)


def save_agenda(audit_dir: Path, agenda: DayAgenda) -> None:
    path = agenda_path(audit_dir, agenda.date)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(agenda.model_dump_json(), encoding="utf-8")


def stamp(agenda: DayAgenda, status: str, errors: list[str], when: datetime | None = None) -> DayAgenda:
    agenda.sync_status = status
    agenda.errors = errors
    if when is not None:
        agenda.last_sync = when
    return agenda
