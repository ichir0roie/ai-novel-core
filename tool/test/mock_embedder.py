#!/usr/bin/env python3
"""埋め込みの偽物。Bedrock を呼ばず、文字の二字組(bigram)から決まったベクトルを作る(同じ文は同じベクトル、字の重なる文ほど近い)。"""
from __future__ import annotations

import hashlib
import math

from data_access_logic.embedder import EmbedKind
from db.schema import EMBEDDING_DIMENSIONS


class MockEmbedder:
    model = "mock-embedder"

    def __init__(self) -> None:
        self.calls: list[tuple[EmbedKind, int]] = []

    def embed(self, texts: list[str], kind: EmbedKind) -> list[list[float]]:
        self.calls.append((kind, len(texts)))
        return [self._vector(text) for text in texts]

    @staticmethod
    def _vector(text: str) -> list[float]:
        vector = [0.0] * EMBEDDING_DIMENSIONS
        grams = [text[i:i + 2] for i in range(max(len(text) - 1, 1))]
        for gram in grams:
            vector[int(hashlib.sha256(gram.encode("utf-8")).hexdigest(), 16) % EMBEDDING_DIMENSIONS] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]
