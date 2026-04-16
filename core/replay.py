"""Read append-only JSONL logs and reconstruct per-run decisions with explicit validity layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.event_contract import hash_integrity_ok, policy_eligible, structural_issues_for_run
from core.event_log import iter_jsonl_events, verify_event_hash


@dataclass
class ReconstructedRun:
    """
    State from replaying one ``run_id``.

    **Layers (do not conflate):**

    - **Structural validity** — correct stages, order, top-level row shape, and **per-event payload
      fields** (including required keys and simple types). Distinct from hash integrity.
    - **Hash integrity** — per-event preimage matches ``event_hash``, and ``previous_event_hash`` links
      form a chain within the run (tamper-evidence for append-only rows).
    - **Policy eligibility** — governance outcome implied by payload fields (evaluation passed,
      approval granted, promotion decided true), independent of whether the log is trustworthy.
    - **Trustworthy promotion** — all of: structural validity, hash integrity, and policy eligibility.
      This is the only combination that should be treated as a defensible promotion decision.
    """

    run_id: str
    events: list[dict[str, Any]] = field(default_factory=list)

    structural_valid: bool = True
    structural_issues: list[str] = field(default_factory=list)

    per_event_hash_ok: bool = True
    hash_chain_ok: bool = True

    evaluation_passed: bool | None = None
    approval_granted: bool | None = None
    promotion_promoted: bool | None = None

    policy_eligible: bool = False
    """True if replayed payloads satisfy the promotion policy (all three gates true)."""

    trustworthy_promotion: bool = False
    """True only when structure + hash integrity + policy eligibility all hold."""

    def summary_lines(self) -> list[str]:
        """Human-readable lines for console output."""

        hi = hash_integrity_ok(self.per_event_hash_ok, self.hash_chain_ok)
        lines: list[str] = [
            f"run_id: {self.run_id}",
            f"events_replayed: {len(self.events)}",
            f"structural_valid: {self.structural_valid}",
            f"structural_issues: {self.structural_issues!r}",
            f"per_event_hash_ok: {self.per_event_hash_ok}",
            f"hash_chain_ok: {self.hash_chain_ok}",
            f"hash_integrity_ok (tamper-evidence): {hi}",
            f"evaluation_passed (payload): {self.evaluation_passed}",
            f"approval_granted (payload): {self.approval_granted}",
            f"promotion_promoted (payload): {self.promotion_promoted}",
            f"policy_eligible: {self.policy_eligible}",
            f"trustworthy_promotion (structure + integrity + policy): {self.trustworthy_promotion}",
        ]
        return lines


def replay_run(log_path: Path, run_id: str) -> ReconstructedRun:
    """
    Load all events for ``run_id`` in file order.

    Validates:

    - **Contract** — required top-level fields, object payload, allowed ``event_type``, and
      event-specific payload keys/types (see ``core.event_contract``).
    - **Structure** — canonical five-stage pipeline order and cardinality.
    - **Hashes** — recomputed preimage vs ``event_hash``; ``previous_event_hash`` vs prior row.
    - **Policy** — promotion eligibility from payload facts (reported separately from trust).
    """

    out = ReconstructedRun(run_id=run_id)
    prev_for_run: str | None = None

    for row in iter_jsonl_events(log_path):
        if not isinstance(row, dict):
            continue
        if row.get("run_id") != run_id:
            continue

        out.events.append(row)

        if not verify_event_hash(row):
            out.per_event_hash_ok = False

        ph = row.get("previous_event_hash")
        if ph != prev_for_run:
            out.hash_chain_ok = False
        prev_for_run = row.get("event_hash")

        et = row.get("event_type")
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}

        if et == "evaluation_completed":
            out.evaluation_passed = bool(payload.get("passed"))
        elif et == "approval_recorded":
            out.approval_granted = bool(payload.get("approved"))
        elif et == "promotion_decided":
            out.promotion_promoted = bool(payload.get("promoted"))

    seq_issues = structural_issues_for_run(out.events)
    if seq_issues:
        out.structural_valid = False
        out.structural_issues.extend(seq_issues)

    out.policy_eligible = policy_eligible(
        evaluation_passed=out.evaluation_passed,
        approval_granted=out.approval_granted,
        promotion_promoted=out.promotion_promoted,
    )

    hi = hash_integrity_ok(out.per_event_hash_ok, out.hash_chain_ok)
    out.trustworthy_promotion = (
        out.structural_valid and hi and out.policy_eligible
    )

    return out


def print_replay_summary(log_path: Path, run_id: str) -> ReconstructedRun:
    """Replay a run and print a short summary to stdout."""

    state = replay_run(log_path, run_id)
    print("--- replay summary ---")
    for line in state.summary_lines():
        print(line)
    print("--- end ---")
    return state
