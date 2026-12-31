#!/usr/bin/env python3
"""アイデアを語で探す入口。

    interface.call(interface.entrance_class("idea.search_ideas.SearchIdeas"),
                   {"keywords": [{"keyword": "血の病", "description": "親から子へ伝わる病"}], "location_id": 58, "time": "1200"})

名前・呼び名に語が入っているアイデアと、意味の近いアイデア(言い換え・表記揺れも)を、点の高い順に返す。言い換えは渡さなくてよい。
`description` を添えると、意味の近さが語の指す事柄に寄る。問いのベクトル(`query_vectors`)は呼ぶ口が足す(`embedding/fill.py`)。
`location_id` を渡すとそこから最上位までの場所に置いたアイデアに、`time` を渡すとその時刻に効くアイデアに絞る。どちらも省ける。
`time` は作品の暦で読む。作品が引数(`location_id`)から決まらなければ、アイデアの暦ごとにその暦で読み、その暦のアイデアから探す。
`maybe` は、何にも当たらなかった語ごとの、下限に届かない近さ。`keywords` が空で `maybe` だけの行は、場違いなものも混ざる候補。
`called` は、その場所・時刻での作中の呼び名(`idea_history` に当たるものがあれば、その名前)。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic import constants
from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.idea.alias import called
from data_access_logic.idea.models import IdeaDraft, QueryVectors
from data_access_logic.idea.resolve_ideas import ResolvedIdea
from data_access_logic.idea.search import search
from data_access_logic.story.scope import calendar_of
from db import story_scope
from db.schema import Idea
from db.stamp import Stamp, using_calendar


class FoundIdea(ResolvedIdea):
    score: float
    keywords: list[str]
    # 意味の近さ(0〜1)。名前の一致だけで当たったか、埋め込みで比べなかったなら空
    similarity: float | None = None
    maybe: dict[str, float] = {}


def _still_maybe(found: list[FoundIdea]) -> list[FoundIdea]:
    """暦ごとに探した結果を合わせたあと、ほかの暦で当たった語の候補を外し、語ごとの件数を `IDEA_VECTOR_TOP` に戻す。"""
    matched = {keyword for idea in found for keyword in idea.keywords}
    ranked: dict[str, list[float]] = {}
    for idea in found:
        for keyword, similarity in idea.maybe.items():
            ranked.setdefault(keyword, []).append(similarity)
    floors = {keyword: sorted(values, reverse=True)[:constants.IDEA_VECTOR_TOP][-1] for keyword, values in ranked.items()}
    for idea in found:
        idea.maybe = {keyword: similarity for keyword, similarity in idea.maybe.items()
                      if keyword not in matched and similarity >= floors[keyword]}
    return [idea for idea in found if idea.keywords or idea.maybe]


class SearchIdeas(SessionEntrypoint):
    # 問いのベクトルを作る元の語の引数(`embedding/fill.py`)
    QUERY_DRAFTS = "keywords"

    def __init__(self, keywords: list[IdeaDraft], location_id: int | None = None, limit: int | None = None,
                 time: Stamp | str | None = None, query_vectors: QueryVectors | None = None):
        self.keywords = keywords
        self.location_id = location_id
        self.limit = limit
        # 作品が決まらないときは暦ごとに読み直すので、渡されたまま持つ
        self.time = time
        self.query_vectors = query_vectors

    def execute(self, s: Session) -> list[FoundIdea]:
        if self.time is None or story_scope.current_story_id() is not None:
            return self._found(s, Stamp.parse(self.time), None)
        found: list[FoundIdea] = []
        for custom_stamp_id in s.scalars(select(Idea.custom_stamp_id).distinct()).all():
            with using_calendar(calendar_of(s, custom_stamp_id)):
                try:
                    time = Stamp.parse(self.time)
                except ValueError:
                    # 暦によって月の数・日の数が違い、ほかの暦の時刻が無い日を指すことがある。その暦のアイデアは外す
                    continue
                found += self._found(s, time, custom_stamp_id)
        return sorted(_still_maybe(found), key=lambda idea: (-idea.score, idea.id))[:self.limit]

    def _found(self, s: Session, time: Stamp | None, custom_stamp_id: int | None) -> list[FoundIdea]:
        hits = search(s, self.keywords, self.location_id, time, limit=self.limit, query_vectors=self.query_vectors,
                      custom_stamp_id=custom_stamp_id, with_maybe=True)
        histories = called(s, [hit.idea.id for hit in hits], self.location_id, time)
        return [
            FoundIdea(id=hit.idea.id, name=hit.idea.name, kind=hit.idea.kind,
                      parent_idea_id=hit.idea.parent_idea_id,
                      called=history.name if (history := histories.get(hit.idea.id)) else hit.idea.name,
                      text=hit.idea.text, score=round(hit.score, 3), keywords=hit.keywords,
                      similarity=None if hit.similarity is None else round(hit.similarity, 3),
                      maybe={keyword: round(similarity, 3) for keyword, similarity in hit.maybe.items()})
            for hit in hits]
