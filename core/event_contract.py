"""
Lightweight event contract: allowed types, top-level keys, and per-event payload fields.

Used by replay and tests. Stdlib only; issues are explicit strings for teaching.

**Layers:** full row validation (``validate_event_record``) includes payload semantics.
Hash preimage checks (``record_has_hash_preimage_fields``) require only the keys needed to
recompute ``event_hash``, so payload contract violations are reported as **structural** issues,
not as hash failures.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

# Canonical pipeline order for a complete run (one event per stage).
PIPELINE_EVENT_ORDER: tuple[str, ...] = (
    "input_received",
    "prediction_made",
    "evaluation_completed",
    "approval_recorded",
    "promotion_decided",
)

ALLOWED_EVENT_TYPES: frozenset[str] = frozenset(PIPELINE_EVENT_ORDER)

# Every stored event must include these keys. ``previous_event_hash`` may be null (JSON) / None (Python).
REQUIRED_TOP_LEVEL_KEYS: tuple[str, ...] = (
    "event_type",
    "timestamp",
    "run_id",
    "payload",
    "previous_event_hash",
    "event_hash",
)

# Required payload keys per ``event_type`` (values validated separately).
REQUIRED_PAYLOAD_KEYS: dict[str, tuple[str, ...]] = {
    "input_received": ("item_id",),
    "prediction_made": ("score", "model_version"),
    "evaluation_completed": ("passed", "threshold", "metric_name", "metric_value"),
    "approval_recorded": ("approved", "approver", "reason"),
    "promotion_decided": ("promoted", "reason"),
}


def _is_json_number_not_bool(value: Any) -> bool:
    """True for int/float JSON numbers; False for bool (bool is a Python int subclass)."""

    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float))


def validate_payload_for_event_type(event_type: str, payload: dict[str, Any]) -> list[str]:
    """
    Return payload-level contract violations for a known ``event_type`` (empty if satisfied).

    Call only when ``payload`` is already a ``dict`` and ``event_type`` is allowed.
    """

    issues: list[str] = []
    required = REQUIRED_PAYLOAD_KEYS.get(event_type, ())
    for key in required:
        if key not in payload:
            issues.append(f"payload_missing_field:{event_type}:{key}")

    if event_type == "input_received" and "item_id" in payload and not isinstance(payload["item_id"], str):
        issues.append("payload_type:input_received:item_id:expected_str")

    if event_type == "prediction_made":
        if "score" in payload:
            if not _is_json_number_not_bool(payload["score"]):
                issues.append("payload_type:prediction_made:score:expected_number")
        if "model_version" in payload and not isinstance(payload["model_version"], str):
            issues.append("payload_type:prediction_made:model_version:expected_str")

    if event_type == "evaluation_completed":
        if "passed" in payload and not isinstance(payload["passed"], bool):
            issues.append("payload_type:evaluation_completed:passed:expected_bool")
        if "threshold" in payload and not _is_json_number_not_bool(payload["threshold"]):
            issues.append("payload_type:evaluation_completed:threshold:expected_number")
        if "metric_name" in payload and not isinstance(payload["metric_name"], str):
            issues.append("payload_type:evaluation_completed:metric_name:expected_str")
        if "metric_value" in payload and not _is_json_number_not_bool(payload["metric_value"]):
            issues.append("payload_type:evaluation_completed:metric_value:expected_number")

    if event_type == "approval_recorded":
        if "approved" in payload and not isinstance(payload["approved"], bool):
            issues.append("payload_type:approval_recorded:approved:expected_bool")
        if "approver" in payload and not isinstance(payload["approver"], str):
            issues.append("payload_type:approval_recorded:approver:expected_str")
        if "reason" in payload and not isinstance(payload["reason"], str):
            issues.append("payload_type:approval_recorded:reason:expected_str")

    if event_type == "promotion_decided":
        if "promoted" in payload and not isinstance(payload["promoted"], bool):
            issues.append("payload_type:promotion_decided:promoted:expected_bool")
        if "reason" in payload and not isinstance(payload["reason"], str):
            issues.append("payload_type:promotion_decided:reason:expected_str")

    return issues


def record_has_hash_preimage_fields(row: dict[str, Any]) -> bool:
    """
    Minimal row shape to compute or verify ``event_hash`` (preimage fields only).

    Intentionally **does not** enforce payload field semantics—those belong to
    ``validate_event_record`` so replay can separate **structural/payload** issues from
    **hash integrity** outcomes.
    """

    if not isinstance(row, dict):
        return False
    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in row:
            return False
    if not isinstance(row.get("payload"), dict):
        return False
    return True


def validate_event_record(row: dict[str, Any]) -> list[str]:
    """
    Return contract violations for one row: top-level shape, then payload fields by type.

    This checks **structure and payload contract**, not cryptographic hash correctness
    (see ``core.event_log.verify_event_hash``).
    """

    issues: list[str] = []

    if not isinstance(row, dict):
        return ["record_not_a_json_object"]

    for key in REQUIRED_TOP_LEVEL_KEYS:
        if key not in row:
            issues.append(f"missing_field:{key}")

    event_type = row.get("event_type")
    if isinstance(event_type, str):
        if event_type not in ALLOWED_EVENT_TYPES:
            issues.append(f"disallowed_event_type:{event_type}")
    elif "event_type" in row:
        issues.append("event_type_not_a_string")

    payload = row.get("payload")
    if "payload" in row and payload is not None and not isinstance(payload, dict):
        issues.append("payload_not_an_object")
        return issues

    if isinstance(event_type, str) and event_type in ALLOWED_EVENT_TYPES and isinstance(payload, dict):
        issues.extend(validate_payload_for_event_type(event_type, payload))

    return issues


def structural_issues_for_run(events: list[dict[str, Any]]) -> list[str]:
    """
    Check **stage sequence** and **cardinality** for one run's events (file order).

    A structurally valid complete run has exactly five events, one per stage, in
    ``PIPELINE_EVENT_ORDER``. Deviations append specific issue codes.
    """

    issues: list[str] = []

    for i, ev in enumerate(events):
        for v in validate_event_record(ev):
            issues.append(f"event_index_{i}:{v}")

    types_in_order = tuple(e.get("event_type") for e in events)

    if types_in_order != PIPELINE_EVENT_ORDER:
        issues.append("pipeline_sequence_not_canonical")
        if len(types_in_order) != len(PIPELINE_EVENT_ORDER):
            issues.append(
                f"stage_count_expected_{len(PIPELINE_EVENT_ORDER)}_got_{len(types_in_order)}"
            )
        for i, expected_type in enumerate(PIPELINE_EVENT_ORDER):
            if i >= len(types_in_order):
                issues.append(f"missing_stage_from_index_{i}_expected_{expected_type}")
                break
            if types_in_order[i] != expected_type:
                issues.append(
                    f"first_sequence_mismatch_at_{i}:expected_{expected_type}_got_{types_in_order[i]!s}"
                )
                break

    counts = Counter(types_in_order)
    if counts.get("promotion_decided", 0) > 1:
        issues.append("duplicate_terminal:promotion_decided")
    if counts.get("input_received", 0) > 1:
        issues.append("duplicate_stage:input_received")

    return issues


def policy_eligible(
    *,
    evaluation_passed: bool | None,
    approval_granted: bool | None,
    promotion_promoted: bool | None,
) -> bool:
    """
    Governance outcome: promotion is **eligible** only if all three recorded facts are true.

    This mirrors ``app/promotion.decide_promotion`` semantics; it operates on values **replayed**
    from payloads, not on structural/hash checks. Callers should only treat this as meaningful
    when structural and hash checks pass.
    """

    return (
        evaluation_passed is True
        and approval_granted is True
        and promotion_promoted is True
    )


def hash_integrity_ok(per_event_hash_ok: bool, hash_chain_valid: bool) -> bool:
    """Single boolean for tamper-evidence checks (per-event preimage + within-run chain)."""

    return per_event_hash_ok and hash_chain_valid
