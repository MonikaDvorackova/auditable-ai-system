"""Unit tests for event contract validation."""

from __future__ import annotations

from core.event_contract import (
    PIPELINE_EVENT_ORDER,
    structural_issues_for_run,
    validate_event_record,
    validate_payload_for_event_type,
)


def _minimal_payload(event_type: str) -> dict:
    """Valid minimal payload per type for structural tests."""

    if event_type == "input_received":
        return {"item_id": "id", "features": {}, "metadata": {}}
    if event_type == "prediction_made":
        return {"score": 0.5, "model_version": "mv", "notes": ""}
    if event_type == "evaluation_completed":
        return {
            "passed": True,
            "threshold": 0.0,
            "metric_name": "score",
            "metric_value": 0.5,
        }
    if event_type == "approval_recorded":
        return {"approved": True, "approver": "a", "reason": "r"}
    if event_type == "promotion_decided":
        return {"promoted": True, "reason": "ok"}
    raise ValueError(event_type)


def test_validate_event_record_accepts_minimal_valid_row() -> None:
    row = {
        "event_type": "input_received",
        "timestamp": "2026-01-01T00:00:00.000000Z",
        "run_id": "rid",
        "payload": {"item_id": "x"},
        "previous_event_hash": None,
        "event_hash": "ab" * 32,
    }
    assert validate_event_record(row) == []


def test_validate_event_record_rejects_missing_key() -> None:
    row = {
        "event_type": "input_received",
        "timestamp": "2026-01-01T00:00:00.000000Z",
        "run_id": "rid",
        "payload": {"item_id": "x"},
        "event_hash": "ab" * 32,
    }
    issues = validate_event_record(row)
    assert any("missing_field:previous_event_hash" == x for x in issues)


def test_validate_event_record_rejects_bad_payload_type() -> None:
    row = {
        "event_type": "input_received",
        "timestamp": "2026-01-01T00:00:00.000000Z",
        "run_id": "rid",
        "payload": [1, 2],
        "previous_event_hash": None,
        "event_hash": "ab" * 32,
    }
    assert "payload_not_an_object" in validate_event_record(row)


def test_validate_event_record_rejects_missing_item_id() -> None:
    row = {
        "event_type": "input_received",
        "timestamp": "2026-01-01T00:00:00.000000Z",
        "run_id": "rid",
        "payload": {},
        "previous_event_hash": None,
        "event_hash": "ab" * 32,
    }
    assert any("payload_missing_field:input_received:item_id" in x for x in validate_event_record(row))


def test_structural_issues_duplicate_promotion() -> None:
    base = {
        "timestamp": "t",
        "run_id": "r",
        "previous_event_hash": None,
        "event_hash": "cd" * 32,
    }
    events = []
    for et in PIPELINE_EVENT_ORDER:
        events.append({**base, "event_type": et, "payload": _minimal_payload(et)})
    events.append({**base, "event_type": "promotion_decided", "payload": _minimal_payload("promotion_decided")})
    issues = structural_issues_for_run(events)
    assert any("duplicate_terminal" in x for x in issues)
