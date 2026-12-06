#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint, record_of
from data_access_logic.plot.cast import plot_of, set_characters, set_mentions
from data_access_logic.episode.record import EpisodeRecord
from data_access_logic.query import common_query
from db.schema import Character, Episode, Location


class CastEpisode(CommitEntrypoint):
    """本文を書く前に、Claude がプロットから決めた登場人物・場所・視点を話に結ぶ。登場人物・場所は話のプロットに書く
    (プロットがまだ無ければ足す)。視点は話に書く。

    登場人物(`plot_character`)は `character_ids` でまるごと置き換える。名前だけ出る人物(話題・回想・噂に名前だけ出る人物)は、
    `mentioned_character_ids` を渡したときだけまるごと置き換える(渡さなければ、登場人物にした人物の分を除いて残す)。
    `location_id` / `viewpoint_character_id` は渡したときだけ書く。
    """

    def __init__(self, episode_id: int, character_ids: list[int], location_id: int | None = None,
                 viewpoint_character_id: int | None = None, mentioned_character_ids: list[int] | None = None):
        self.episode_id = episode_id
        self.character_ids = character_ids
        self.location_id = location_id
        self.viewpoint_character_id = viewpoint_character_id
        self.mentioned_character_ids = mentioned_character_ids

    def execute(self, s: Session) -> EpisodeRecord:
        self.check_exists(s, Location, self.location_id, "location_id")
        record = common_query.get_row(s, Episode, self.episode_id)
        for character_id in [*self.character_ids, *(self.mentioned_character_ids or []), self.viewpoint_character_id]:
            self.check_exists(s, Character, character_id, "character_id")
        plot = plot_of(s, record)
        if self.location_id is not None:
            plot.location_id = self.location_id
        if self.viewpoint_character_id is not None:
            record.viewpoint_character_id = self.viewpoint_character_id
        s.flush()
        set_characters(s, plot.id, self.character_ids)
        if self.mentioned_character_ids is not None:
            set_mentions(s, plot.id, self.mentioned_character_ids, self.character_ids)
        return record_of(s, EpisodeRecord, record)
