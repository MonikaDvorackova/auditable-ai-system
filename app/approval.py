"""Approval stage: an explicit decision recorded after evaluation."""

from __future__ import annotations

from app.schemas import ApprovalDecision, EvaluationResult


def approval_for_run(
    evaluation: EvaluationResult,
    *,
    approved: bool,
    approver: str,
    reason: str,
) -> ApprovalDecision:
    """
    Produce the approval record for this run.

    Callers may enforce policy (for example: refuse approval when evaluation failed).
    The pipeline logs whatever decision is returned — the important part is that the
    decision exists as its own event, not that it is always "yes".
    """

    return ApprovalDecision(approved=approved, approver=approver, reason=reason)
