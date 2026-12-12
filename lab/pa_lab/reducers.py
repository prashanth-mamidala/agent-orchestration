"""Pure reducers used as LangGraph state-channel merge functions. They never mutate their inputs."""
from __future__ import annotations

CONFLICT = "CONFLICT"


def dedupe_append(left: list[str] | None, right: list[str] | str | None) -> list[str]:
    """Append new evidence IDs, keeping first-seen order and dropping duplicates."""
    base = list(left or [])
    incoming = [right] if isinstance(right, str) else list(right or [])
    return base + [x for x in incoming if x not in base]


def resolve_authoritative(left: str | None, right: str | None) -> str | None:
    """Agreeing values pass; contradictory authoritative values become CONFLICT (never a silent overwrite)."""
    if not left:
        return right
    if not right:
        return left
    return left if left == right else CONFLICT
