"""Integration tests: pipeline output, replay semantics, tampering, and ordering."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.pipeline import run_pipeline
from app.schemas import PipelineInput
from core.event_contract import PIPELINE_EVENT_ORDER
from core.event_log import iter_jsonl_events
from core.replay import replay_run


@pytest.fixture()
def log_path(tmp_path: Path) -> Path:
    return tmp_path / "events.jsonl"


def test_happy_path_trustworthy_promotion(log_path: Path) -> None:
    inp = PipelineInput(item_id="t-happy", metadata={"case": "happy"})
    r = run_pipeline(
        inp,
        log_path,
        threshold=0.0,
        approval_granted=True,
        approver="qa",
        approval_reason="ok",
    )
    assert r.promotion.promoted is True

    s = replay_run(log_path, r.run_id)
    assert s.structural_valid is True
    assert s.structural_issues == []
    assert s.per_event_hash_ok is True
    assert s.hash_chain_ok is True
    assert s.policy_eligible is True
    assert s.trustworthy_promotion is True


def test_failed_evaluation_not_policy_eligible(log_path: Path) -> None:
    inp = PipelineInput(item_id="t-fail-eval")
    r = run_pipeline(
        inp,
        log_path,
        threshold=99.0,
        approval_granted=True,
        approver="qa",
        approval_reason="n/a",
    )
    assert r.promotion.promoted is False

    s = replay_run(log_path, r.run_id)
    assert s.structural_valid is True
    assert s.evaluation_passed is False
    assert s.promotion_promoted is False
    assert s.policy_eligible is False
    assert s.trustworthy_promotion is False


def test_approval_denied_not_policy_eligible(log_path: Path) -> None:
    inp = PipelineInput(item_id="t-deny-approval")
    r = run_pipeline(
        inp,
        log_path,
        threshold=0.0,
        approval_granted=False,
        approver="security",
        approval_reason="no_sign_off",
    )
    assert r.promotion.promoted is False

    s = replay_run(log_path, r.run_id)
    assert s.structural_valid is True
    assert s.approval_granted is False
    assert s.policy_eligible is False
    assert s.trustworthy_promotion is False


def test_tampered_event_hash_breaks_per_event_hash(log_path: Path) -> None:
    inp = PipelineInput(item_id="t-tamper-hash")
    r = run_pipeline(
        inp,
        log_path,
        threshold=0.0,
        approval_granted=True,
        approver="qa",
        approval_reason="ok",
    )

    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    row = json.loads(lines[0])
    row["event_hash"] = "0" * 64
    lines[0] = json.dumps(row, ensure_ascii=False)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    s = replay_run(log_path, r.run_id)
    assert s.per_event_hash_ok is False
    assert s.trustworthy_promotion is False


def test_broken_previous_event_hash_chain(log_path: Path) -> None:
    inp = PipelineInput(item_id="t-broken-chain")
    r = run_pipeline(
        inp,
        log_path,
        threshold=0.0,
        approval_granted=True,
        approver="qa",
        approval_reason="ok",
    )

    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    row = json.loads(lines[1])
    row["previous_event_hash"] = "deadbeef" * 8
    lines[1] = json.dumps(row, ensure_ascii=False)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    s = replay_run(log_path, r.run_id)
    assert s.hash_chain_ok is False
    assert s.trustworthy_promotion is False


def test_invalid_event_order_not_structurally_valid(log_path: Path) -> None:
    inp = PipelineInput(item_id="t-bad-order")
    r = run_pipeline(
        inp,
        log_path,
        threshold=0.0,
        approval_granted=True,
        approver="qa",
        approval_reason="ok",
    )

    rows = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 5
    # Swap evaluation_completed and approval_recorded — five events, wrong canonical order.
    rows[2], rows[3] = rows[3], rows[2]
    log_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n", encoding="utf-8")

    s = replay_run(log_path, r.run_id)
    assert s.structural_valid is False
    assert any("pipeline_sequence_not_canonical" in x for x in s.structural_issues)
    assert s.trustworthy_promotion is False


def test_missing_required_stage_not_structurally_valid(log_path: Path) -> None:
    inp = PipelineInput(item_id="t-missing")
    r = run_pipeline(
        inp,
        log_path,
        threshold=0.0,
        approval_granted=True,
        approver="qa",
        approval_reason="ok",
    )

    rows = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    truncated = rows[:-1]
    log_path.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in truncated) + "\n", encoding="utf-8")

    s = replay_run(log_path, r.run_id)
    assert s.structural_valid is False
    assert any("stage_count" in x or "missing_stage" in x for x in s.structural_issues)
    assert s.trustworthy_promotion is False


def test_pipeline_event_order_constant_matches_emitters() -> None:
    """Guardrail: canonical order in contract matches pipeline emission order."""

    assert PIPELINE_EVENT_ORDER == (
        "input_received",
        "prediction_made",
        "evaluation_completed",
        "approval_recorded",
        "promotion_decided",
    )


def test_iter_jsonl_roundtrip(log_path: Path) -> None:
    inp = PipelineInput(item_id="t-roundtrip")
    r = run_pipeline(inp, log_path, threshold=0.0, approval_granted=True, approver="qa", approval_reason="ok")
    loaded = list(iter_jsonl_events(log_path))
    assert len(loaded) == 5
    assert {e["run_id"] for e in loaded} == {r.run_id}
