# Auditable AI System

**Scope:** This repository is a **minimal reference implementation**—a teaching artifact for traceable AI **decision** records. It is **not** a complete governance platform, GRC suite, or organizational policy engine.

Reference implementation of a **decision-auditable** AI delivery path: explicit pipeline stages, append-only JSONL, hash-linked events, replay that separates **structure** (including **per-event payload contracts**), **integrity**, and **policy**, and `pytest` coverage for critical replay behavior.

The goal is not sample ML code. It is a **narrow, honest model** of how engineering systems make AI changes reviewable: what happened, in what order, whether the record is internally consistent, and whether governance rules would permit promotion.

## Framing: auditable decisions, not “model accuracy”

Production AI changes fail reviews for reasons notebooks rarely capture: ambiguous inputs, unversioned artifacts, missing sign-off, or unrecoverable history. This repository demonstrates **decision traceability**—a sequence of recorded facts with mechanical checks—so “promote” is an outcome you can **justify from evidence**, not an interpretation of a cell output.

Three notions are kept **explicitly separate** (see `core/replay.py`, `core/event_contract.py`):

| Notion | Meaning here |
|--------|----------------|
| **Structural validity** | The run has the expected stages in order, rows satisfy top-level keys, `event_type` allow-list, object `payload`, and **required payload fields per event type** (with simple primitive checks). |
| **Hash integrity (tamper-evidence)** | Each row’s `event_hash` matches the canonical preimage; `previous_event_hash` links to the prior row in the same `run_id`. Computed from preimage fields only—**not** conflated with payload contract rules. |
| **Policy eligibility** | Values replayed from payloads satisfy the promotion rule: evaluation passed, approval granted, and `promotion_decided` is true—mirroring `app/promotion.py`. Readable from an **incoherent** log; **not** sufficient on its own. |

**Trustworthy promotion** (`trustworthy_promotion`) is the conjunction: structural validity ∧ hash integrity ∧ policy eligibility. That is the only state that should be treated as a defensible “yes” when the log is the system of record.

## Why notebook success is insufficient

Offline metrics answer a different question than operational change control. This codebase encodes the gap as **mechanisms**: gates, approvals, append-only records, and replay—not as narrative.

## Architecture (diagram)

```mermaid
flowchart LR
  subgraph app [app]
    P[pipeline.py]
    E[evaluation.py]
    A[approval.py]
    M[promotion.py]
    S[schemas.py]
  end
  subgraph core [core]
    L[event_log.py JSONL + hash]
    C[event_contract.py]
    R[replay.py]
    U[utils.py]
  end
  P --> E
  P --> A
  P --> M
  P --> L
  L --> C
  R --> C
  R --> L
  L --> U
```

Plain ASCII equivalent:

```
  [pipeline] --> [evaluation / approval / promotion]
       |
       v
  [JsonlEventLog] ---> [event_contract: row + payload checks]
       ^                        ^
       |                        |
       +-------- [replay_run] ---+
```

## Architecture (table)

| Module | Responsibility |
|--------|----------------|
| `app/pipeline.py` | Orchestrates stages; emits ordered events. |
| `app/evaluation.py` | Threshold gate. |
| `app/approval.py` | Records an explicit approval decision. |
| `app/promotion.py` | Policy when *executing* a run (must match replay semantics). |
| `app/schemas.py` | Dataclass payload shapes. |
| `core/event_contract.py` | Allowed `event_type`, top-level keys, **per-event payload required keys/types**, canonical stage order, policy helpers. |
| `core/event_log.py` | Append-only JSONL writer; preimage hash; `verify_event_hash` (preimage fields only). |
| `core/replay.py` | Per-`run_id` replay: structure + payload contract, integrity, policy, trust bit. |
| `core/utils.py` | Canonical JSON + SHA-256. |

## Event flow (canonical run)

1. `input_received`  
2. `prediction_made`  
3. `evaluation_completed`  
4. `approval_recorded`  
5. `promotion_decided`  

Each line is one JSON object: `event_type`, `timestamp`, `run_id`, `payload`, `previous_event_hash` (null for the first event in a run), `event_hash` (SHA-256 over a canonical preimage including the previous hash).

**Payload contracts** (enforced on replay as part of structural validity): e.g. `input_received` requires `item_id`; `prediction_made` requires `score` (number) and `model_version` (string); `evaluation_completed` requires `passed`, `threshold`, `metric_name`, `metric_value`; `approval_recorded` requires `approved`, `approver`, `reason`; `promotion_decided` requires `promoted`, `reason`. See `REQUIRED_PAYLOAD_KEYS` in `core/event_contract.py`.

Replay additionally checks: **wrong order**, **missing stages**, **duplicate terminal** (`promotion_decided` more than once), and **duplicate start** (`input_received` more than once) where applicable.

## Quick start

Python **3.11+** recommended (3.10+ generally works). Runtime code uses the standard library only; tests require `pytest`.

```bash
cd auditable-ai-systems
pip install -r requirements.txt
PYTHONPATH=. python examples/run_example.py
PYTHONPATH=. pytest
```

The example writes `logs/events.jsonl` (it deletes an existing file for a clean demo).

Continuous integration: GitHub Actions runs `pytest` with `PYTHONPATH=.` on push and pull requests (Python 3.11).

## Example replay output (shape)

```
--- replay summary ---
run_id: …
events_replayed: 5
structural_valid: True
structural_issues: []
per_event_hash_ok: True
hash_chain_ok: True
hash_integrity_ok (tamper-evidence): True
evaluation_passed (payload): True
approval_granted (payload): True
promotion_promoted (payload): True
policy_eligible: True
trustworthy_promotion (structure + integrity + policy): True
--- end ---
```

## Append-only logs and hash chaining

Append-only storage is a minimal **non-repudiation** story for “what was asserted when.” Per-event hashing plus `previous_event_hash` is a **lightweight tamper check** on the serialized facts: alter a field, and either the row hash or the chain breaks. It is **not** a security boundary by itself (no signing, no trusted time, no secure storage)—see limitations.

## Limitations of this MVP

- **Not a governance platform** — no workflows, ticketing, or org-wide policy administration.  
- **No authentication** — `approver` is a string in the payload, not a verified identity.  
- **No signing** — hashes are not signed; anyone with write access can append new lines.  
- **Per-run chain only** — the first event in each `run_id` uses `previous_event_hash: null`; cross-run chaining is not implemented.  
- **Policy is minimal** — threshold + boolean approval + promotion rule; no calibration, drift, or fairness.  
- **No transport or storage security** — JSONL on disk is a teaching stand-in for durable, access-controlled telemetry.  
- **Payload contracts are shallow** — required keys and primitive types only; no schema versioning or optional-field evolution rules.  

These limits are intentional: the point is **clear semantics** and **testable replay**, not feature completeness.

## Notebooks

`notebooks/01_exploration.ipynb` and `02_evaluation.ipynb` stay minimal: they point at the same functions the pipeline uses without duplicating the system.

## License

Use freely for teaching and internal reference; retain provenance when forking for coursework.
