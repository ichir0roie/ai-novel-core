#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode.event_links import links_of
from data_access_logic.episode.record import EpisodeEventRecord
from data_access_logic.query import common_query
from db.schema import Episode, EpisodeEvent


class UnlinkEpisodeEvents(CommitEntrypoint):
    """話から出来事の結びを外す(出来事そのものは消さない)。結んでいない出来事は飛ばす。返すのは、残った結び。"""

    def __init__(self, episode_id: int, event_ids: list[int]):
        self.episode_id = episode_id
        self.event_ids = event_ids

    def execute(self, s: Session) -> list[EpisodeEventRecord]:
        episode = common_query.get_row(s, Episode, self.episode_id)
        # 一行ずつ消して、守り(`db/guard.py`)に AI の書き手が作者の結びを外すのを止めさせる
        for row in s.scalars(select(EpisodeEvent).where(
                EpisodeEvent.episode_id == episode.id, EpisodeEvent.event_id.in_(self.event_ids))).all():
            s.delete(row)
        s.flush()
        return links_of(s, episode_id=episode.id)
