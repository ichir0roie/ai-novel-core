#!/usr/bin/env python3
"""埋め込みの流れ。古い文を作り直し(`refresh_embeddings`)、探す語・文をベクトルにする(`query_vectors`・`plot_query_vectors`)。

ベクトルは流れの側(手元・web のセッション)で作り、db の段にはできたベクトルを渡す。検索の前に古い分を作り直すので、
どこから行を直しても(画面・入口・`ops/` のスクリプト)、書く側に作り直しを任せずに済む。
"""
from __future__ import annotations

import logging

from data_access_logic.caller import call
from data_access_logic.embedder import Embedder, EmbeddingUnavailable, current
from data_access_logic.embedding import steps as embedding_steps
from data_access_logic.embedding.documents import EmbeddedTable
from data_access_logic.idea.models import IdeaDraft, QueryVectors

logger = logging.getLogger(__name__)

# 一回の書き込みの段に渡すベクトルの数(API の要求の大きさを Lambda の上限 6MB より十分小さく保つ)
STORE_BATCH = 96


def refresh_embeddings(embedder: Embedder, table: EmbeddedTable) -> int:
    """作り直した文の数。"""
    stale = call(embedding_steps.stale_documents, embedding_steps.StaleForm(model=embedder.model, table=table))
    for start in range(0, len(stale), STORE_BATCH):
        chunk = stale[start:start + STORE_BATCH]
        vectors = embedder.embed([document.text for document in chunk], "document")
        call(embedding_steps.store_vectors, embedding_steps.StoreForm(model=embedder.model, vectors=[
            embedding_steps.StoredVector(**document.model_dump(exclude={"text"}), embedding=vector)
            for document, vector in zip(chunk, vectors, strict=True)]))
    if stale:
        logger.info(f"埋め込みを作り直した: {table} の {len(stale)} 件({embedder.model})")
    return len(stale)


def query_text(draft: IdeaDraft) -> str:
    # 種別は付けない。付けても狙いのアイデアの近さは変わらず、無関係な語が分類のアイデアに近く出る
    # (2026-12-30 に実データで比べ、設定に無い語 8 件の下限を超える当たりが、語だけなら 7 件から 2 件、説明つきなら 4 件から 1 件に減った)
    return draft.keyword + (f"。{draft.description}" if draft.description else "")


def query_vectors(drafts: list[IdeaDraft]) -> QueryVectors | None:
    """古い埋め込みを作り直してから、語ごとの問いのベクトル(`drafts` と同じ順)。埋め込みが使えなければ None(名前の一致だけで探す)。"""
    embedder = current()
    if embedder is None or not drafts:
        return None
    try:
        refresh_embeddings(embedder, EmbeddedTable.IDEA)
        return QueryVectors(model=embedder.model, vectors=embedder.embed([query_text(draft) for draft in drafts], "query"))
    except EmbeddingUnavailable as error:
        logger.warning(f"埋め込みが使えないので、名前の一致だけで探す: {error}")
        return None


def plot_query_vectors(text: str | None) -> QueryVectors | None:
    """古いプロットの埋め込みを作り直してから、探す文の問いのベクトル。文が無ければ(プロットを渡して探すとき)ベクトルは空で、
    そのプロットの作ってある埋め込みと比べる。埋め込みが使えなければ None。"""
    embedder = current()
    if embedder is None:
        return None
    try:
        refresh_embeddings(embedder, EmbeddedTable.PLOT)
        return QueryVectors(model=embedder.model, vectors=embedder.embed([text], "query") if text else [])
    except EmbeddingUnavailable as error:
        logger.warning(f"埋め込みが使えない: {error}")
        return None
