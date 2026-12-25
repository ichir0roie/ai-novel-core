#!/usr/bin/env python3
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode.ruby import rubied_text
from data_access_logic.query import common_query
from db.schema import Episode


class RefreshedRubyText(BaseModel):
    id: int
    title: str


class RefreshRubyText(CommitEntrypoint):
    """話のルビ付きの文(`episode.ruby_text`)を、今の本文と読みから作り直す。本文は変えない。返すのは中身の変わった話だけ。
    本文を保存すれば一緒に作るので、使うのは、読みを足した・直したあとと、まだルビ付きの文の無い話。"""

    def __init__(self, episode_ids: list[int]):
        self.episode_ids = episode_ids

    def execute(self, s: Session) -> list[RefreshedRubyText]:
        refreshed = []
        for episode_id in self.episode_ids:
            episode = common_query.get_row(s, Episode, episode_id)
            text = rubied_text(s, episode)
            if text != episode.ruby_text:
                episode.ruby_text = text
                refreshed.append(RefreshedRubyText(id=episode.id, title=episode.title))
        return refreshed
