"""External-effect ledger (JSON lines), kept outside the graph so repeated effects are countable."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def append_effect(ledger: Path, kind: str, key: str | None = None, once: bool = False) -> bool:
    """Append an effect line. With once=True the effect is skipped when the idempotency key already exists."""
    if once and key and ledger.exists():
        for line in ledger.read_text().splitlines():
            if json.loads(line).get("key") == key:
                return False
    with ledger.open("a") as handle:
        handle.write(json.dumps({"kind": kind, "key": key, "pid": os.getpid()}) + "\n")
    return True


def read_ledger(ledger: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in ledger.read_text().splitlines()] if ledger.exists() else []
