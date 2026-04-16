#!/usr/bin/env python3
"""
Run two end-to-end flows against a JSONL log: one promotable, one rejected.

Usage (from repository root)::

    PYTHONPATH=. python examples/run_example.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.pipeline import PipelineResult, run_pipeline
from app.schemas import PipelineInput
from core.replay import print_replay_summary


def main() -> None:
    log_path = ROOT / "logs" / "events.jsonl"

    # Fresh demo file: remove if you want to accumulate across runs instead.
    if log_path.exists():
        log_path.unlink()

    happy = PipelineInput(
        item_id="customer-42",
        features={"country": "US", "tier": "premium"},
        metadata={"source": "example"},
    )

    print("=== Happy path (evaluation pass + approval + promotion) ===")
    # Choose threshold low enough that mock_predict(happy) passes — mock score is deterministic.
    # customer-42 hash → score; we use threshold 0.0 to guarantee pass for demo clarity.
    r1: PipelineResult = run_pipeline(
        happy,
        log_path,
        threshold=0.0,
        approval_granted=True,
        approver="alice",
        approval_reason="metrics_within_slo",
    )
    print(f"run_id: {r1.run_id}")
    print(f"promoted: {r1.promotion.promoted} ({r1.promotion.reason})")
    print_replay_summary(log_path, r1.run_id)

    print("\n=== Rejected path (evaluation fails — promotion blocked) ===")
    blocked = PipelineInput(
        item_id="customer-99",
        features={"country": "DE", "tier": "standard"},
        metadata={"source": "example"},
    )
    # Raise threshold above any possible mock score (scores are in [0,1)).
    r2: PipelineResult = run_pipeline(
        blocked,
        log_path,
        threshold=1.5,
        approval_granted=True,
        approver="bob",
        approval_reason="would_approve_if_metrics_ok",
    )
    print(f"run_id: {r2.run_id}")
    print(f"promoted: {r2.promotion.promoted} ({r2.promotion.reason})")
    print_replay_summary(log_path, r2.run_id)

    print(f"\nLog file (append-only JSONL): {log_path}")


if __name__ == "__main__":
    main()
