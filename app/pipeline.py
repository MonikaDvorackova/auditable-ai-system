"""End-to-end orchestration: mock model, evaluation, approval, promotion — all logged."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.approval import approval_for_run
from app.evaluation import evaluate_prediction
from app.promotion import decide_promotion
from app.schemas import (
    ApprovalDecision,
    EvaluationResult,
    PipelineInput,
    PredictionResult,
    PromotionDecision,
)
from core.event_log import JsonlEventLog, LoggedEvent, new_run_id


@dataclass(frozen=True)
class PipelineResult:
    """In-memory summary of a single run (audit trail remains the source of truth)."""

    run_id: str
    prediction: PredictionResult
    evaluation: EvaluationResult
    approval: ApprovalDecision
    promotion: PromotionDecision
    last_event_hash: str


def mock_predict(inp: PipelineInput, *, model_version: str = "mock-regressor-v1") -> PredictionResult:
    """
    Deterministic toy "model": derive a score from hashed item_id for repeatable demos.

    This is not ML; it is a stand-in for a real inference call that would still be wrapped
    the same way (log inputs/outputs, version the artifact).
    """

    # Simple deterministic pseudo-score in [0, 1) from item_id — stable across processes.
    digest = 0
    for ch in inp.item_id:
        digest = (digest * 131 + ord(ch)) % 1_000_000
    score = (digest % 1000) / 1000.0
    return PredictionResult(score=score, model_version=model_version, notes="mock_deterministic_score")


def run_pipeline(
    inp: PipelineInput,
    log_path: Path,
    *,
    threshold: float,
    approval_granted: bool,
    approver: str,
    approval_reason: str,
) -> PipelineResult:
    """
    Execute one full pipeline run: predict → evaluate → approve → promote, emitting events.

    Event order:
        input_received → prediction_made → evaluation_completed → approval_recorded → promotion_decided
    """

    run_id = new_run_id()
    log = JsonlEventLog(log_path)

    prev_hash: str | None = None

    def emit(event_type: str, payload: dict[str, Any]) -> LoggedEvent:
        nonlocal prev_hash
        ev = log.append_event(event_type, run_id, payload, prev_hash)
        prev_hash = ev.event_hash
        return ev

    emit("input_received", inp.to_payload_dict())

    prediction = mock_predict(inp)
    emit("prediction_made", prediction.to_payload_dict())

    evaluation = evaluate_prediction(prediction, threshold=threshold)
    emit("evaluation_completed", evaluation.to_payload_dict())

    approval = approval_for_run(
        evaluation,
        approved=approval_granted,
        approver=approver,
        reason=approval_reason,
    )
    emit("approval_recorded", approval.to_payload_dict())

    promotion = decide_promotion(evaluation, approval)
    last = emit("promotion_decided", promotion.to_payload_dict())

    return PipelineResult(
        run_id=run_id,
        prediction=prediction,
        evaluation=evaluation,
        approval=approval,
        promotion=promotion,
        last_event_hash=last.event_hash,
    )
