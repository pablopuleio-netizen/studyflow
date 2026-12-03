import json
from datetime import datetime

from app.calendar.audit_log import commit_audit_batch
from app.calendar.models import RawCalendarEvent


def _event(event_id: str, updated: str, summary: str) -> RawCalendarEvent:
    return RawCalendarEvent(
        calendar_id="cal-demo",
        calendar_name="ESTUDIO FICTICIO",
        event_id=event_id,
        summary=summary,
        description="",
        start=datetime(2026, 11, 19, 9, 0),
        end=datetime(2026, 11, 19, 9, 30),
        updated=updated,
    )


def test_same_version_is_not_appended_again(tmp_path):
    legacy = tmp_path / "2026-11-19.jsonl"
    legacy.write_text("", encoding="utf-8")
    original = legacy.read_bytes()
    first = _event("evt-1", "2026-11-19T10:00:00Z", "Participante demostración V2 GABI")
    second = _event("evt-2", "2026-11-19T10:00:00Z", "Participante demostración SOLO LABO GABI")

    created = commit_audit_batch(tmp_path, [first, second])
    repeated = commit_audit_batch(tmp_path, [first, second])

    assert created.received == 2
    assert created.new == 2
    assert created.unchanged == 0
    assert created.updated == 0
    assert repeated.received == 2
    assert repeated.new == 0
    assert repeated.unchanged == 2
    assert repeated.updated == 0
    assert legacy.read_bytes() == original
    assert sum(1 for line in created.snapshot.read_text(encoding="utf-8").splitlines() if line.strip()) == 2


def test_updated_version_is_kept_and_linked_to_the_previous_one(tmp_path):
    original = _event("evt-1", "2026-11-19T10:00:00Z", "Participante demostración V2 GABI")
    changed = _event("evt-1", "2026-11-19T12:00:00Z", "Participante demostración V2 GABI presencial")
    other_activity = _event("evt-2", "2026-11-19T10:00:00Z", "Participante demostración V2 GABI")

    commit_audit_batch(tmp_path, [original, other_activity])
    result = commit_audit_batch(tmp_path, [changed, other_activity])
    lines = [json.loads(line) for line in result.snapshot.read_text(encoding="utf-8").splitlines() if line.strip()]

    assert result.received == 2
    assert result.new == 0
    assert result.unchanged == 1
    assert result.updated == 1
    assert len(lines) == 3
    revised = lines[-1]
    assert revised["event_id"] == "evt-1"
    assert revised["previous_audit_id"] == "cal-demo|evt-1|2026-11-19T10:00:00Z"
    assert revised["audit_id"] == "cal-demo|evt-1|2026-11-19T12:00:00Z"


def test_legacy_audit_is_only_read_and_same_version_is_unchanged(tmp_path):
    legacy = tmp_path / "2026-11-19.jsonl"
    legacy_event = _event("evt-legacy", "2026-11-19T08:00:00Z", "Participante demostración WEEK64")
    legacy.write_text(legacy_event.model_dump_json() + "\n", encoding="utf-8")
    before = legacy.read_bytes()

    result = commit_audit_batch(tmp_path, [legacy_event])

    assert result.received == 1
    assert result.new == 0
    assert result.unchanged == 1
    assert result.updated == 0
    assert legacy.read_bytes() == before
    assert not result.snapshot.exists() or result.snapshot.read_text(encoding="utf-8").strip() == ""
