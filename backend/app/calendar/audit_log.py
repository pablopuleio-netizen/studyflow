import json
from dataclasses import dataclass
from pathlib import Path

from .models import RawCalendarEvent

SNAPSHOT_NAME = "sync-versions.jsonl"


@dataclass(frozen=True)
class AuditBatchResult:
    received: int
    new: int
    unchanged: int
    updated: int
    snapshot: Path


def known_revision(audit_dir: Path, calendar_id: str, event_id: str) -> str:
    latest = ""
    for path in sorted(audit_dir.glob("*.jsonl")):
        for record in _read_records(path):
            if str(record.get("calendar_id")) == calendar_id and str(record.get("event_id")) == event_id:
                latest = str(record.get("updated") or "")
    return latest


def audit_identity(event: RawCalendarEvent) -> str:
    return f"{event.calendar_id}|{event.event_id}|{event.updated}"


def _read_records(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def commit_audit_batch(audit_dir: Path, events: list[RawCalendarEvent]) -> AuditBatchResult:
    """Agrega solo versiones nuevas. No reescribe los jsonl ya existentes."""

    audit_dir.mkdir(parents=True, exist_ok=True)
    snapshot = audit_dir / SNAPSHOT_NAME
    known: dict[str, dict] = {}
    latest_for_event: dict[tuple[str, str], str] = {}

    for path in sorted(audit_dir.glob("*.jsonl")):
        if path.name == SNAPSHOT_NAME:
            continue
        for record in _read_records(path):
            _index(known, latest_for_event, record)
    for record in _read_records(snapshot):
        _index(known, latest_for_event, record)

    new_count = 0
    unchanged = 0
    updated = 0
    to_append: list[RawCalendarEvent] = []
    for event in events:
        identity = audit_identity(event)
        event_key = (event.calendar_id, event.event_id)
        if identity in known:
            unchanged += 1
            continue
        previous = latest_for_event.get(event_key, "")
        if previous:
            updated += 1
            event = event.model_copy(update={"previous_audit_id": previous, "audit_id": identity})
        else:
            new_count += 1
            event = event.model_copy(update={"audit_id": identity})
        to_append.append(event)
        stored = event.model_dump(mode="json")
        _index(known, latest_for_event, stored)

    if to_append:
        with snapshot.open("a", encoding="utf-8") as handle:
            for event in to_append:
                handle.write(event.model_dump_json())
                handle.write("\n")

    return AuditBatchResult(
        received=len(events),
        new=new_count,
        unchanged=unchanged,
        updated=updated,
        snapshot=snapshot,
    )


def _index(known: dict[str, dict], latest_for_event: dict[tuple[str, str], str], record: dict) -> None:
    calendar_id = str(record.get("calendar_id", ""))
    event_id = str(record.get("event_id", ""))
    updated = str(record.get("updated", ""))
    identity = record.get("audit_id") or f"{calendar_id}|{event_id}|{updated}"
    known[str(identity)] = record
    latest_for_event[(calendar_id, event_id)] = str(identity)
