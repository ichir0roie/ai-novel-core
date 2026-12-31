#!/usr/bin/env python3
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode.ruby import rubied_in_story
from data_access_logic.query import common_query
from db.schema import Episode


class RubiedEpisode(BaseModel):
    id: int
    title: str


class AddRuby(CommitEntrypoint):
    """話の本文(`main_text`)に、読みのある名前のルビを書き込む。もう付いているルビは変えない。返すのは本文の変わった話だけ。
    `ReviseEpisode` は一緒に付けるので、使うのは、読みを足したあとと、`CommitEpisode`(画面の保存)で書いた話。"""

    def __init__(self, episode_ids: list[int]):
        self.episode_ids = episode_ids

    def execute(self, s: Session) -> list[RubiedEpisode]:
        changed = []
        for episode_id in self.episode_ids:
            episode = common_query.get_row(s, Episode, episode_id)
            text = rubied_in_story(s, episode.story_id, episode.main_text)
            if text != episode.main_text:
                episode.main_text = text
                changed.append(RubiedEpisode(id=episode.id, title=episode.title))
        return changed
