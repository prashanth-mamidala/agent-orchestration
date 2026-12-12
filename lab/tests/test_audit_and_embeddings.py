from __future__ import annotations

from pathlib import Path

from pa_lab.audit import append_entry, read_entries, verify_chain
from pa_lab.embeddings import DIMS, hash_embed


def test_hash_embed_is_deterministic_and_unit_length() -> None:
    first, second = hash_embed(["imaging order attached"]), hash_embed(["imaging order attached"])
    assert first == second and len(first[0]) == DIMS
    assert abs(sum(x * x for x in first[0]) - 1.0) < 1e-9


def test_hash_embed_empty_text_does_not_divide_by_zero() -> None:
    assert hash_embed([""])[0] == [0.0] * DIMS


def test_audit_chain_verifies_and_detects_edit(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    for event in ("one", "two", "three"):
        append_entry(path, event, {"id": event})
    assert verify_chain(path) == (True, None)
    lines = path.read_text().splitlines()
    path.write_text("\n".join([lines[0], lines[1].replace('"two"', '"TWO"'), lines[2]]) + "\n")
    ok, bad = verify_chain(path)
    assert ok is False and bad == 2


def test_audit_chain_cannot_detect_tail_truncation(tmp_path: Path) -> None:
    path = tmp_path / "b.jsonl"
    for event in ("one", "two", "three"):
        append_entry(path, event, {})
    lines = path.read_text().splitlines()
    path.write_text("\n".join(lines[:-1]) + "\n")
    assert verify_chain(path) == (True, None) and len(read_entries(path)) == 2
