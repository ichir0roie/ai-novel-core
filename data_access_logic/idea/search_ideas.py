#!/usr/bin/env python3
"""アイデアを語で探す入口。

    interface.call(interface.entrance_class("idea.search_ideas.SearchIdeas"),
                   {"keywords": [{"keyword": "血の病", "description": "親から子へ伝わる病"}], "location_id": 58, "time": "1200"})

名前・呼び名に語が入っているアイデアと、意味の近いアイデア(言い換え・表記揺れも)を、点の高い順に返す。言い換えは渡さなくてよい。
`description` を添えると、意味の近さが語の指す事柄に寄る。問いのベクトル(`query_vectors`)は呼ぶ口が足す(`embedding/fill.py`)。
`location_id` を渡すとそこから最上位までの場所に置いたアイデアに、`time` を渡すとその時刻に効くアイデアに絞る。
`called` は、その場所・時刻での作中の呼び名(`idea_history` に当たるものがあれば、その名前)。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.idea.alias import called
from data_access_logic.idea.models import IdeaDraft, QueryVectors
from data_access_logic.idea.resolve_ideas import ResolvedIdea
from data_access_logic.idea.search import search
from db.stamp import Stamp


class FoundIdea(ResolvedIdea):
    score: float
    keywords: list[str]
    # 意味の近さ(0〜1)。名前の一致だけで当たったか、埋め込みで比べなかったなら空
    similarity: float | None = None


class SearchIdeas(SessionEntrypoint):
    # 問いのベクトルを作る元の語の引数(`embedding/fill.py`)
    QUERY_DRAFTS = "keywords"

    def __init__(self, keywords: list[IdeaDraft], location_id: int | None = None, limit: int | None = None,
                 time: Stamp | str | None = None, query_vectors: QueryVectors | None = None):
        self.keywords = keywords
        self.location_id = location_id
        self.limit = limit
        self.time = Stamp.parse(time)
        self.query_vectors = query_vectors

    def execute(self, s: Session) -> list[FoundIdea]:
        hits = search(s, self.keywords, self.location_id, self.time, limit=self.limit, query_vectors=self.query_vectors)
        histories = called(s, [hit.idea.id for hit in hits], self.location_id, self.time)
        return [
            FoundIdea(id=hit.idea.id, name=hit.idea.name, kind=hit.idea.kind,
                      parent_idea_id=hit.idea.parent_idea_id,
                      called=history.name if (history := histories.get(hit.idea.id)) else hit.idea.name,
                      text=hit.idea.text, score=round(hit.score, 3), keywords=hit.keywords,
                      similarity=None if hit.similarity is None else round(hit.similarity, 3))
            for hit in hits]
