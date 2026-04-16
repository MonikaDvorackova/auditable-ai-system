"""Small helpers: canonical serialization and hashing for audit events."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def normalize_for_json(obj: Any) -> Any:
    """
    Recursively normalize structures so two logically equal payloads serialize the same way.

    Dict keys are sorted at every level; lists preserve order.
    """

    if isinstance(obj, dict):
        return {k: normalize_for_json(obj[k]) for k in sorted(obj.keys())}
    if isinstance(obj, list):
        return [normalize_for_json(x) for x in obj]
    return obj


def canonical_event_body_for_hash(
    event_type: str,
    timestamp: str,
    run_id: str,
    payload: dict[str, Any],
    previous_event_hash: str | None,
) -> str:
    """
    Build a deterministic string used as the preimage for ``event_hash``.

    The hash intentionally excludes ``event_hash`` itself; it includes the prior hash to chain runs.
    """

    body: dict[str, Any] = {
        "event_type": event_type,
        "timestamp": timestamp,
        "run_id": run_id,
        "payload": normalize_for_json(payload),
        "previous_event_hash": previous_event_hash,
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(text: str) -> str:
    """Return lowercase hex SHA-256 of UTF-8 encoded text."""

    return hashlib.sha256(text.encode("utf-8")).hexdigest()
