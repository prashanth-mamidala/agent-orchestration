"""Append-only, hash-chained audit log. Entries hold identifiers and references only, never copied clinical or policy text.

This is a demonstration of a mechanism (tamper evidence by chaining), not a compliance claim.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

GENESIS = "0" * 64


@dataclass(frozen=True)
class AuditEntry:
    seq: int
    event: str
    refs: dict[str, str]
    prev_hash: str
    hash: str


def _digest(seq: int, event: str, refs: dict[str, str], prev_hash: str) -> str:
    body = json.dumps({"seq": seq, "event": event, "refs": refs, "prev_hash": prev_hash}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def read_entries(path: Path) -> list[AuditEntry]:
    if not path.exists():
        return []
    return [AuditEntry(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]


def append_entry(path: Path, event: str, refs: dict[str, str]) -> AuditEntry:
    entries = read_entries(path)
    prev = entries[-1].hash if entries else GENESIS
    seq = len(entries) + 1
    entry = AuditEntry(seq=seq, event=event, refs=dict(refs), prev_hash=prev, hash=_digest(seq, event, refs, prev))
    with path.open("a") as handle:
        handle.write(json.dumps(asdict(entry)) + "\n")
    return entry


def verify_chain(path: Path) -> tuple[bool, int | None]:
    """Return (ok, first_bad_seq). Detects edits and reordering; cannot detect truncation of the tail."""
    prev = GENESIS
    for entry in read_entries(path):
        if entry.prev_hash != prev or entry.hash != _digest(entry.seq, entry.event, entry.refs, entry.prev_hash):
            return False, entry.seq
        prev = entry.hash
    return True, None
