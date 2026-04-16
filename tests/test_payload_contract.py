"""Tests for event-type payload contracts (replay structural layer)."""

from __future__ import annotations

import json
from pathlib import Path

from app.pipeline import run_pipeline
from app.schemas import PipelineInput
from core.event_contract import validate_payload_for_event_type
from core.replay import replay_run
from core.utils import canonical_event_body_for_hash, sha256_hex


def _recompute_hash_chain_from(rows: list[dict], start_index: int) -> None:
    """After editing ``rows[start_index]``, refresh ``event_hash`` values and ``previous_event_hash`` forward."""

    for j in range(start_index, len(rows)):
        row = rows[j]
        prev = row["previous_event_hash"]
        row["event_hash"] = sha256_hex(
            canonical_event_body_for_hash(
                str(row["event_type"]),
                str(row["timestamp"]),
                str(row["run_id"]),
                dict(row["payload"]),
                prev if prev is not None else None,
            )
        )
        if j + 1 < len(rows):
            rows[j + 1]["previous_event_hash"] = row["event_hash"]


def test_evaluation_missing_metric_value() -> None:
    payload = {
        "passed": True,
        "threshold": 0.0,
        "metric_name": "score",
    }
    issues = validate_payload_for_event_type("evaluation_completed", payload)
    assert any("payload_missing_field:evaluation_completed:metric_value" in x for x in issues)


def test_approval_missing_approver() -> None:
    payload = {"approved": True, "reason": "x"}
    issues = validate_payload_for_event_type("approval_recorded", payload)
    assert any("payload_missing_field:approval_recorded:approver" in x for x in issues)


def test_prediction_score_wrong_type_string() -> None:
    payload = {"score": "not-a-number", "model_version": "v1"}
    issues = validate_payload_for_event_type("prediction_made", payload)
    assert any("payload_type:prediction_made:score:expected_number" in x for x in issues)


def test_replay_payload_contract_separate_from_hash_integrity(tmp_path: Path) -> None:
    """
    Drop ``metric_value`` from evaluation payload, then recompute hashes so integrity holds.

    Structural validation should still fail; per-event hash and chain checks remain ok.
    """

    log_path = tmp_path / "e.jsonl"
    inp = PipelineInput(item_id="p1")
    r = run_pipeline(
        inp,
        log_path,
        threshold=0.0,
        approval_granted=True,
        approver="qa",
        approval_reason="ok",
    )

    rows = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    idx = next(i for i, row in enumerate(rows) if row["event_type"] == "evaluation_completed")
    ev = rows[idx]
    ev["payload"] = {k: v for k, v in ev["payload"].items() if k != "metric_value"}
    _recompute_hash_chain_from(rows, idx)

    log_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")

    s = replay_run(log_path, r.run_id)
    assert s.per_event_hash_ok is True
    assert s.hash_chain_ok is True
    assert s.structural_valid is False
    assert any("metric_value" in issue for issue in s.structural_issues)
