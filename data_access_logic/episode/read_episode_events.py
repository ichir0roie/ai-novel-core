#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.episode.event_links import links_of
from data_access_logic.episode.record import EpisodeEventRecord
from data_access_logic.query import common_query
from db.schema import Episode, Event


class ReadEpisodeEvents(SessionEntrypoint):
    """話に結んだ出来事か、出来事を結んだ話を読む。話と出来事の id は別々の表の連番で重なるので、どちらか一つを引数の名前で渡す。"""

    def __init__(self, episode_id: int | None = None, event_id: int | None = None):
        if (episode_id is None) == (event_id is None):
            raise ValueError("episode_id・event_id のどちらか一つだけを渡す")
        self.episode_id = episode_id
        self.event_id = event_id

    def execute(self, s: Session) -> list[EpisodeEventRecord]:
        if self.episode_id is not None:
            common_query.get_row(s, Episode, self.episode_id)
        else:
            common_query.get_row(s, Event, self.event_id)
        return links_of(s, episode_id=self.episode_id, event_id=self.event_id)
