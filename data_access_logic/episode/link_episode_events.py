#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode.event_links import links_of
from data_access_logic.episode.form import EpisodeEventLinkForm
from data_access_logic.episode.record import EpisodeEventRecord
from data_access_logic.query import common_query
from db.schema import Episode, EpisodeEvent, Event


class LinkEpisodeEvents(CommitEntrypoint):
    """話に出来事を結ぶ。もう結んである出来事は、使い方だけを直す。返すのは、その話に結んだ出来事のすべて。"""

    def __init__(self, episode_id: int, links: list[EpisodeEventLinkForm]):
        self.episode_id = episode_id
        self.links = links

    def execute(self, s: Session) -> list[EpisodeEventRecord]:
        episode = common_query.get_row(s, Episode, self.episode_id)
        for link in self.links:
            self.check_exists(s, Event, link.event_id, "event_id")
        existing = {row.event_id: row for row in s.scalars(
            select(EpisodeEvent).where(EpisodeEvent.episode_id == episode.id)).all()}
        for link in self.links:
            row = existing.get(link.event_id)
            if row is None:
                row = EpisodeEvent(episode_id=episode.id, event_id=link.event_id)
                s.add(row)
                existing[link.event_id] = row
            if row.use != link.use.value:
                row.use = link.use.value
        s.flush()
        return links_of(s, episode_id=episode.id)
