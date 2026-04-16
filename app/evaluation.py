"""Evaluation stage: treat metrics as a gate, not as a report."""

from __future__ import annotations

from app.schemas import EvaluationResult, PredictionResult


def evaluate_prediction(
    prediction: PredictionResult,
    *,
    threshold: float,
    metric_name: str = "score",
) -> EvaluationResult:
    """
    Compare a mock model output to a fixed threshold.

    This is intentionally tiny: the point is an explicit pass/fail gate that downstream
    stages can depend on, with the outcome logged as an auditable fact.
    """

    value = prediction.score
    passed = value >= threshold
    return EvaluationResult(
        passed=passed,
        threshold=threshold,
        metric_name=metric_name,
        metric_value=value,
    )
