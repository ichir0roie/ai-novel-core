#!/usr/bin/env python3
"""web のセッションの埋め込み。AWS の鍵を持たないので、画面の SSR の口(`gui/web/app/api/embeddings`)に作ってもらう。"""
from __future__ import annotations

from data_access_logic.embedder import EmbedKind, EmbeddingUnavailable
from web_session.transport import ApiError, post

# 一回の要求で送る文の数(`gui/web/app/api/embeddings/route.ts` の MAX_TEXTS より少なく)
_BATCH = 480


class WebEmbedder:
    # SSR の既定のモデル(`gui/web/lib/embedding.ts`)。返った名前で確かめる
    model = "cohere.embed-v4:0"

    def embed(self, texts: list[str], kind: EmbedKind) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _BATCH):
            try:
                returned = post("/api/embeddings", {"texts": texts[start:start + _BATCH], "kind": kind})
            except ApiError as error:
                raise EmbeddingUnavailable(f"画面の SSR で埋め込みを作れない: {error}") from error
            if returned["model"] != self.model:
                raise EmbeddingUnavailable(f"SSR のモデル {returned['model']} が、このセッションの {self.model} と違う")
            vectors += returned["vectors"]
        return vectors
