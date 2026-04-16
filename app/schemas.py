"""Typed shapes for pipeline inputs and event payloads (dataclasses, stdlib only)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class PipelineInput:
    """A single item entering the simulated AI pipeline."""

    item_id: str
    features: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_payload_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-friendly dict for event ``payload`` fields."""

        return asdict(self)


@dataclass(frozen=True)
class PredictionResult:
    """Output of the mock model step."""

    score: float
    model_version: str
    notes: str = ""

    def to_payload_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvaluationResult:
    """Result of comparing the prediction against a policy threshold."""

    passed: bool
    threshold: float
    metric_name: str
    metric_value: float

    def to_payload_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ApprovalDecision:
    """Explicit human or policy gate recorded as an auditable decision."""

    approved: bool
    approver: str
    reason: str

    def to_payload_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PromotionDecision:
    """Final promotion outcome for a run (e.g., deploy artifact, enable flag)."""

    promoted: bool
    reason: str

    def to_payload_dict(self) -> dict[str, Any]:
        return asdict(self)
