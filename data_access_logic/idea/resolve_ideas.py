#!/usr/bin/env python3
"""洗い出した語をアイデアと照らす、claude が呼ぶ入口(中間段を claude が自分で回すとき)。

    interface.call(interface.entrance_class("idea.resolve_ideas.ResolveIdeas"),
                   {"ideas": [{"keyword": "虫憑き", "description": "…", "kind": "呼称", "start": "1190"}],
                    "location_id": 61, "time": "1200/04/01"})

`time` は出来事の時刻。その時刻に効くアイデアだけを引く。
当たったアイデアとその上位(下位は付けない)を `ideas` に返す。作中の呼び名(`idea_history`)に当たっても本質の
アイデアにそろえ、その場所・時刻での呼び名を `called` に付ける。どれにも当たらなかった語は、`kind` の種別で
新しいアイデアとして足し、`candidates` に返す。語が名前・呼び名に入っていなくても、意味が同じものとみなすほど近ければ結んで
足さない。それより遠い近いアイデアは `near` に返す(作者が `MergeIdea` で畳むかを決める)。
問いのベクトル(`query_vectors`)は、手元・web のセッションでは呼ぶ口が埋め込みで作って足し(`embedding/fill.py`)、画面は SSR が足す。足した候補は、履歴の行で語の `start` から `end` まで効く。
`start` は `time` と下書きの中身からある程度はっきり言えるときだけ付け、言えなければ省く(省けば `time` から効く)。`end` は分かるときだけ付ける。
`hits` は語が直接当たったアイデア(`ideas` と同じく、`time` を渡せば、始まりの決まった履歴の行がその時刻に掛かるものだけ)。
話の本文なら、プロットの語で呼んで造語を候補として足しておくと、本文の材料の設定に載る(スキル `episode`)。
"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.idea.context import resolve_ideas
from data_access_logic.idea.models import IdeaMaterial, IdeaHistoryMaterial, IdeaDraft, NearIdea, QueryVectors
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
    candidates: list[ResolvedIdea]
    near: list[NearIdea] = []


def _resolved(idea: IdeaMaterial, history: IdeaHistoryMaterial | None = None) -> ResolvedIdea:
    return ResolvedIdea(id=idea.id, name=idea.name, kind=idea.kind,
                        parent_idea_id=idea.parent_idea_id,
                        called=history.name if history else idea.name, text=idea.text)


class ResolveIdeas(CommitEntrypoint):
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
                             hits=[idea.id for idea in context.hits],
                             candidates=[_resolved(idea) for idea in context.candidates], near=context.near)
