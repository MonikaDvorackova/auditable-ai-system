"""Append-only JSONL event log with hash-chained events."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from core.event_contract import record_has_hash_preimage_fields
from core.utils import canonical_event_body_for_hash, sha256_hex


def utc_now_iso() -> str:
    """UTC timestamp in ISO 8601 format with ``Z`` suffix."""

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def new_run_id() -> str:
    """Opaque identifier for one end-to-end pipeline execution."""

    return str(uuid.uuid4())


@dataclass(frozen=True)
class LoggedEvent:
    """One persisted audit record (one JSON object per line in the log file)."""

    event_type: str
    timestamp: str
    run_id: str
    payload: dict[str, Any]
    previous_event_hash: str | None
    event_hash: str

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "event_type": self.event_type,
            "timestamp": self.timestamp,
            "run_id": self.run_id,
            "payload": self.payload,
            "previous_event_hash": self.previous_event_hash,
            "event_hash": self.event_hash,
        }


class JsonlEventLog:
    """
    Append-only JSONL sink.

    Each append computes ``event_hash`` from the event fields plus ``previous_event_hash``,
    forming a simple hash chain per log file order.
    """

    def __init__(self, log_path: Path) -> None:
        self._path = log_path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def path(self) -> Path:
        return self._path

    def append_event(
        self,
        event_type: str,
        run_id: str,
        payload: dict[str, Any],
        previous_event_hash: str | None,
    ) -> LoggedEvent:
        """
        Append a single event and return the materialized record (including hashes).

        This method opens the file once per event (simple, obvious I/O). For higher throughput,
        a long-lived file handle would batch writes — omitted here on purpose.
        """

        timestamp = utc_now_iso()
        preimage = canonical_event_body_for_hash(
            event_type, timestamp, run_id, payload, previous_event_hash
        )
        event_hash = sha256_hex(preimage)
        record = LoggedEvent(
            event_type=event_type,
            timestamp=timestamp,
            run_id=run_id,
            payload=payload,
            previous_event_hash=previous_event_hash,
            event_hash=event_hash,
        )
        line = json.dumps(record.to_json_dict(), ensure_ascii=False) + "\n"
        with self._path.open("a", encoding="utf-8") as f:
            f.write(line)
        return record


def iter_jsonl_events(log_path: Path) -> Iterator[dict[str, Any]]:
    """Yield decoded JSON objects from a JSONL file (skips empty lines)."""

    with log_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def verify_event_hash(record: dict[str, Any]) -> bool:
    """
    Recompute ``event_hash`` for a stored record and compare to ``event_hash``.

    Uses only **preimage fields** (see ``record_has_hash_preimage_fields``), not full payload
    semantics. Payload contract violations are structural issues on replay, not hash failures.
    """

    if not record_has_hash_preimage_fields(record):
        return False
    try:
        payload = record["payload"]
        preimage = canonical_event_body_for_hash(
            str(record["event_type"]),
            str(record["timestamp"]),
            str(record["run_id"]),
            payload,
            record["previous_event_hash"] if record["previous_event_hash"] is not None else None,
        )
    except (KeyError, TypeError, ValueError):
        return False
    return sha256_hex(preimage) == str(record.get("event_hash", ""))
