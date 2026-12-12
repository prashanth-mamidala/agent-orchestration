from __future__ import annotations

from pathlib import Path

from pa_lab.state_store import StateStore


def test_save_assigns_increasing_sequence_per_thread(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "s.sqlite")
    assert store.save("T1", "a", {"x": 1}) == 1
    assert store.save("T1", "b", {"x": 2}) == 2
    assert store.save("T2", "a", {"x": 9}) == 1


def test_get_latest_specific_and_missing(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "s.sqlite")
    store.save("T1", "a", {"x": 1})
    store.save("T1", "b", {"x": 2})
    assert store.get("T1") == (2, {"x": 2})
    assert store.get("T1", 1) == (1, {"x": 1})
    assert store.get("T1", 7) is None and store.get("OTHER") is None


def test_history_lists_labels_in_order_and_delete_removes_thread(tmp_path: Path) -> None:
    store = StateStore(tmp_path / "s.sqlite")
    store.save("T1", "a", {})
    store.save("T1", "b", {})
    assert store.history("T1") == [(1, "a"), (2, "b")]
    assert store.delete_thread("T1") == 2 and store.history("T1") == []
