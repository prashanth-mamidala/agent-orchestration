"""Application-written checkpoint store for AutoGen team state (the layer L6 asks whether an application can build).

AutoGen 0.7.5 documents save_state()/load_state() returning a dictionary; storing, keying and versioning it is left to the application.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class StateStore:
    def __init__(self, db: Path) -> None:
        self._conn = sqlite3.connect(str(db))
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS checkpoint (thread_id TEXT, seq INTEGER, label TEXT, saved_at TEXT, state_json TEXT, PRIMARY KEY (thread_id, seq))"
        )
        self._conn.commit()

    def save(self, thread_id: str, label: str, state: dict[str, Any]) -> int:
        row = self._conn.execute("SELECT COALESCE(MAX(seq), 0) FROM checkpoint WHERE thread_id = ?", (thread_id,)).fetchone()
        seq = int(row[0]) + 1
        self._conn.execute(
            "INSERT INTO checkpoint VALUES (?, ?, ?, ?, ?)",
            (thread_id, seq, label, datetime.now(timezone.utc).isoformat(timespec="seconds"), json.dumps(state)),
        )
        self._conn.commit()
        return seq

    def get(self, thread_id: str, seq: int | None = None) -> tuple[int, dict[str, Any]] | None:
        if seq is None:
            row = self._conn.execute("SELECT seq, state_json FROM checkpoint WHERE thread_id = ? ORDER BY seq DESC LIMIT 1", (thread_id,)).fetchone()
        else:
            row = self._conn.execute("SELECT seq, state_json FROM checkpoint WHERE thread_id = ? AND seq = ?", (thread_id, seq)).fetchone()
        return (int(row[0]), json.loads(row[1])) if row else None

    def history(self, thread_id: str) -> list[tuple[int, str]]:
        rows = self._conn.execute("SELECT seq, label FROM checkpoint WHERE thread_id = ? ORDER BY seq", (thread_id,)).fetchall()
        return [(int(seq), str(label)) for seq, label in rows]

    def delete_thread(self, thread_id: str) -> int:
        cur = self._conn.execute("DELETE FROM checkpoint WHERE thread_id = ?", (thread_id,))
        self._conn.commit()
        return cur.rowcount
