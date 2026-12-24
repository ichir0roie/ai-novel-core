#!/usr/bin/env python3
"""文を、意味の近さで比べるベクトルにする口。

手元は Amazon Bedrock を直に呼び(`ai/bedrock/embedder.py`)、web のセッションは画面の SSR の口(`web_session/embedder.py`)を通す。
API の Lambda は NAT の無い VPC にいて Bedrock に届かず、ローカル版(`.docs/local.md`)は Bedrock を使わないので、埋め込みを持たない(`current()` が None)。そのときアイデアの検索は
名前の一致だけで動く。差し替えは `embedding_with` で行う(web のセッションの流れ・テストの偽物)。
"""
from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache
from typing import Literal, Protocol

# 問い(探す語)と文書(探される行)で、同じモデルの別の向きの埋め込みを使う(短い語で長い文を探すため)
EmbedKind = Literal["query", "document"]


class EmbeddingUnavailable(RuntimeError):
    """埋め込みを作れなかった(権限・通信・上限)。検索は名前の一致だけで続ける。"""


class Embedder(Protocol):
    # 作ったベクトルの行に残すモデルの名前。名前が変われば、前のモデルの行は古いとみなして作り直す
    model: str

    def embed(self, texts: list[str], kind: EmbedKind) -> list[list[float]]: ...


# `DEM_EMBED_MODEL` にこれを置くと、埋め込みを使わない(ローカル版の `.env`)
NO_EMBEDDING = "none"

_embedder: ContextVar[Embedder | None] = ContextVar("embedder", default=None)


@cache
def _default() -> Embedder | None:
    if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") or os.environ.get("DEM_EMBED_MODEL") == NO_EMBEDDING:
        return None
    from ai.bedrock.embedder import BedrockEmbedder

    return BedrockEmbedder()


def current() -> Embedder | None:
    return _embedder.get() or _default()


@contextmanager
def embedding_with(embedder: Embedder | None) -> Iterator[None]:
    token = _embedder.set(embedder)
    try:
        yield
    finally:
        _embedder.reset(token)
