#!/usr/bin/env python3
"""埋め込みの db の段(`data_access_logic/step.py`)。ベクトルを作るのは流れ(`data_access_logic/flows/embedding.py`)か画面の SSR で、
段は古い文を返すのと、作ったベクトルを書くのだけをする(API の Lambda は Bedrock に届かない)。"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from data_access_logic.embedding.documents import EmbeddedTable, EmbeddingDocument, EmbeddingSource, all_documents
from data_access_logic.step import db_step
from db.schema import EMBEDDING_SOURCE_CONSTRAINT, Embedding, Idea, IdeaHistory, Plot


class StaleForm(BaseModel):
    model: str
    # 探す前に作り直すのは、その検索で引く表の分だけ(アイデアを探すのに、プロットの作り直しを待たせない)。
    # 画面はアイデアの文を保存したときにだけ、表を渡さずに呼ぶ
    table: EmbeddedTable = EmbeddedTable.IDEA


@db_step
def stale_documents(s: Session, form: StaleForm) -> list[EmbeddingDocument]:
    """`model` のベクトルが無いか、埋め込んだ文が今の文と食い違う文。"""
    stored = {(idea_id, history_id, plot_id, part): source_hash for idea_id, history_id, plot_id, part, source_hash in s.execute(
        select(Embedding.idea_id, Embedding.idea_history_id, Embedding.plot_id, Embedding.part, Embedding.source_hash)
        .where(Embedding.model == form.model)).all()}
    return [document for document in all_documents(s, form.table) if stored.get(document.key) != document.source_hash]


class StoredVector(EmbeddingSource):
    # 埋め込んだ文の sha256。段の中で今の文から計算し直さない(読んでから書くまでに文が直されても、古い文のハッシュが残って次に作り直る)
    source_hash: str
    embedding: list[float]


class StoreForm(BaseModel):
    model: str
    vectors: list[StoredVector]


@db_step
def store_vectors(s: Session, form: StoreForm) -> int:
    """書いた行の数。同じ出どころ・部分・モデルの行があれば書き換える(人物ごとに並べて回る流れどうしがぶつかっても落ちない)。"""
    # 古い文を読んでから書くまでに消された行は飛ばす(外部キーで書き込みごと落ちないように)
    idea_ids = set(s.scalars(select(Idea.id).where(
        Idea.id.in_({vector.idea_id for vector in form.vectors if vector.idea_id is not None}))))
    history_ids = set(s.scalars(select(IdeaHistory.id).where(
        IdeaHistory.id.in_({vector.idea_history_id for vector in form.vectors if vector.idea_history_id is not None}))))
    plot_ids = set(s.scalars(select(Plot.id).where(
        Plot.id.in_({vector.plot_id for vector in form.vectors if vector.plot_id is not None}))))
    kept = [vector for vector in form.vectors
            if vector.idea_id in idea_ids or vector.idea_history_id in history_ids or vector.plot_id in plot_ids]
    if not kept:
        return 0
    statement = insert(Embedding).values([
        {"idea_id": vector.idea_id, "idea_history_id": vector.idea_history_id, "plot_id": vector.plot_id, "part": vector.part,
         "model": form.model, "source_hash": vector.source_hash, "embedding": vector.embedding}
        for vector in kept])
    s.execute(statement.on_conflict_do_update(
        constraint=EMBEDDING_SOURCE_CONSTRAINT,
        set_={"source_hash": statement.excluded.source_hash, "embedding": statement.excluded.embedding}))
    return len(kept)
