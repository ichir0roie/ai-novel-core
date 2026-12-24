#!/usr/bin/env python3
"""埋め込む文を、出どころの行から組む。

アイデアは名前(`種別: 名前`)と本文(`名前: 本文`)を一本ずつ、アイデアの来歴(呼び名)は行ごとに `呼び名: 受け止め方` を一本。
来歴の文には本質の名前を入れない(作中の人物が知る形だけにして、人物の記憶を探る検索にもそのまま使えるようにする)。
プロットは題と本文を一本にする。文の無いプロットは埋め込まない。
"""
from __future__ import annotations

import enum
import hashlib

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.query.plot_query import has_text
from db.schema import EmbeddingPart, Idea, IdeaHistory, Plot


class EmbeddedTable(enum.StrEnum):
    # アイデアと、その来歴(呼び名)
    IDEA = "idea"
    PLOT = "plot"


class EmbeddingSource(BaseModel):
    """どの行のどの部分か。`db.schema.Embedding` の出どころの列と同じ形。"""

    idea_id: int | None = None
    idea_history_id: int | None = None
    plot_id: int | None = None
    part: EmbeddingPart

    @property
    def key(self) -> tuple[int | None, int | None, int | None, str]:
        return self.idea_id, self.idea_history_id, self.plot_id, self.part


class EmbeddingDocument(EmbeddingSource):
    text: str
    source_hash: str


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _document(text: str, **source) -> EmbeddingDocument:
    return EmbeddingDocument(text=text, source_hash=text_hash(text), **source)


def joined(head: str, body: str | None) -> str:
    return f"{head}: {body}" if body and body.strip() else head


def idea_documents(idea_id: int, name: str, kind: str, text: str | None) -> list[EmbeddingDocument]:
    return [_document(joined(kind, name), idea_id=idea_id, part=EmbeddingPart.NAME),
            _document(joined(name, text), idea_id=idea_id, part=EmbeddingPart.TEXT)]


def history_document(history_id: int, name: str, detail: str | None) -> EmbeddingDocument:
    return _document(joined(name, detail), idea_history_id=history_id, part=EmbeddingPart.CALLED)


def plot_document(plot_id: int, name: str, text: str) -> EmbeddingDocument:
    return _document(f"{name}\n{text}", plot_id=plot_id, part=EmbeddingPart.TEXT)


def all_documents(s: Session, table: EmbeddedTable) -> list[EmbeddingDocument]:
    """`table` の埋め込むべき文の全部。列だけを読む(関連を読まない)。"""
    if table is EmbeddedTable.PLOT:
        return [plot_document(plot_id, name, text) for plot_id, name, text in s.execute(
            select(Plot.id, Plot.name, Plot.text).where(has_text()).order_by(Plot.id)).all()]
    documents = [document for idea_id, name, kind, text in s.execute(
        select(Idea.id, Idea.name, Idea.kind, Idea.text).order_by(Idea.id)).all()
        for document in idea_documents(idea_id, name, kind, text)]
    documents += [history_document(history_id, name, detail) for history_id, name, detail in s.execute(
        select(IdeaHistory.id, IdeaHistory.name, IdeaHistory.detail).order_by(IdeaHistory.id)).all()]
    return documents
