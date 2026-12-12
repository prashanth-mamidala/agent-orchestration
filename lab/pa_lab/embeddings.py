"""Deterministic stand-in embedding (hashed bag of words). Tests store indexing and ranking mechanics, not semantic quality."""
from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence

DIMS = 64


def hash_embed(texts: Sequence[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for text in texts:
        vec = [0.0] * DIMS
        for word in text.lower().split():
            vec[int(hashlib.sha256(word.encode()).hexdigest(), 16) % DIMS] += 1.0
        norm = math.sqrt(sum(x * x for x in vec)) or 1.0
        vectors.append([x / norm for x in vec])
    return vectors
