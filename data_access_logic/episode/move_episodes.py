#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode.record import EpisodeHead
from data_access_logic.query import common_query
from db.schema import Episode, Plot, Story


class MoveEpisodes(CommitEntrypoint):
    def __init__(self, episode_ids: list[int], story_id: int):
        self.episode_ids = episode_ids
        self.story_id = story_id

    def execute(self, s: Session) -> list[EpisodeHead]:
        common_query.get_row(s, Story, self.story_id)
        for episode_id in self.episode_ids:
            common_query.get_row(s, Episode, episode_id)
        s.execute(update(Episode).where(Episode.id.in_(self.episode_ids)).values(story_id=self.story_id))
        # 話のプロットも同じ作品へ移す(題・時刻・登場人物はプロットが持つ)
        s.execute(update(Plot).where(Plot.id.in_(select(Episode.plot_id).where(Episode.id.in_(self.episode_ids))))
                  .values(story_id=self.story_id))
        rows = s.scalars(select(Episode).where(Episode.id.in_(self.episode_ids))
                         .order_by(*common_query.episode_order())
                         .execution_options(populate_existing=True)).all()
        return [EpisodeHead.model_validate(row) for row in rows]
