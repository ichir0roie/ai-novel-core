#!/usr/bin/env python3
from __future__ import annotations

from pydantic import BaseModel

from data_access_logic.embedder import current
from data_access_logic.embedding.documents import EmbeddedTable
from data_access_logic.entrypoint import Entrypoint
from data_access_logic.flows.embedding import refresh_embeddings

__all__ = ["RefreshEmbeddings"]


class RefreshedEmbeddings(BaseModel):
    model: str
    refreshed: int


# 古い・無い埋め込みを全部作り直す(モデルを替えた・初めて入れた・まとめて直したとき)。ふだんは検索の前に古い分だけ作り直る
class RefreshEmbeddings(Entrypoint):
    STORY_FROM_ARGS = False

    def result(self) -> RefreshedEmbeddings:
        embedder = current()
        if embedder is None:
            raise RuntimeError("埋め込みが使えない(API の Lambda では作れない。手元か web のセッションから呼ぶ)")
        return RefreshedEmbeddings(model=embedder.model, refreshed=sum(
            refresh_embeddings(embedder, table) for table in EmbeddedTable))
