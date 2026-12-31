#!/usr/bin/env python3
"""洗い出した語をアイデアと照らす、claude が呼ぶ入口(中間段を claude が自分で回すとき)。引くだけで、足さない。

    interface.call(interface.entrance_class("idea.resolve_ideas.ResolveIdeas"),
                   {"ideas": [{"keyword": "虫憑き", "description": "…", "kind": "呼称"}],
                    "location_id": 61, "time": "1200/04/01"})

`time` は出来事の時刻。その時刻に効くアイデアだけを引く。
当たったアイデアとその上位(下位は付けない)を `ideas` に返す。作中の呼び名(`idea_history`)に当たっても本質の
アイデアにそろえ、その場所・時刻での呼び名を `called` に付ける。`hits` は語が直接当たったアイデア。
`maybe` は、何にも当たらなかった語に意味の近い順の候補(場違いなものも混ざる)。同じ事柄が無いかを読んでから「無い」とする。
当たらない語を設定として足すなら、話に出た語は `episode_session.add_ideas.AddIdeas`、ほかは `idea.commit_idea.CommitIdea`。
問いのベクトル(`query_vectors`)は、手元・web のセッションでは呼ぶ口が埋め込みで作って足し(`embedding/fill.py`)、画面は SSR が足す。
"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.idea.context import resolve_ideas
from data_access_logic.idea.models import IdeaMaterial, IdeaHistoryMaterial, IdeaDraft, MaybeIdea, QueryVectors
from db.stamp import Stamp


class ResolvedIdea(BaseModel):
    id: int
    name: str
    kind: str
    parent_idea_id: int | None = None
    called: str
    text: str | None = None


class ResolvedIdeas(BaseModel):
    ideas: list[ResolvedIdea]
    hits: list[int]
    maybe: list[MaybeIdea]


def _resolved(idea: IdeaMaterial, history: IdeaHistoryMaterial | None = None) -> ResolvedIdea:
    return ResolvedIdea(id=idea.id, name=idea.name, kind=idea.kind,
                        parent_idea_id=idea.parent_idea_id,
                        called=history.name if history else idea.name, text=idea.text)


class ResolveIdeas(SessionEntrypoint):
    # 問いのベクトルを作る元の語の引数(`embedding/fill.py`)
    QUERY_DRAFTS = "ideas"

    def __init__(self, ideas: list[IdeaDraft], location_id: int | None = None, time: Stamp | str | None = None,
                 query_vectors: QueryVectors | None = None):
        self.ideas = ideas
        self.location_id = location_id
        self.time = Stamp.parse(time)
        self.query_vectors = query_vectors

    def execute(self, s: Session) -> ResolvedIdeas:
        context = resolve_ideas(s, self.ideas, self.location_id, self.time, query_vectors=self.query_vectors)
        return ResolvedIdeas(ideas=[_resolved(related.idea, related.history) for related in context.related],
                             hits=[idea.id for idea in context.hits], maybe=context.maybe)
