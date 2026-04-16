"""Promotion stage: combine evaluation and approval into a promotion verdict."""

from __future__ import annotations

from app.schemas import ApprovalDecision, EvaluationResult, PromotionDecision


def decide_promotion(
    evaluation: EvaluationResult,
    approval: ApprovalDecision,
) -> PromotionDecision:
    """
    Promotion is allowed only when evaluation passed and approval was granted.

    Any other combination yields a negative promotion decision with an explicit reason
    string suitable for logs and post-incident review.
    """

    if not evaluation.passed:
        return PromotionDecision(
            promoted=False,
            reason="evaluation_did_not_pass",
        )
    if not approval.approved:
        return PromotionDecision(
            promoted=False,
            reason="approval_not_granted",
        )
    return PromotionDecision(
        promoted=True,
        reason="evaluation_passed_and_approval_granted",
    )
