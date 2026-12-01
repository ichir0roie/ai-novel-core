#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode.record import EpisodeHead
from data_access_logic.query import common_query
from db.schema import CharacterSpeech, Episode, EpisodeCharacter, EpisodeSummary, EpisodeTextHistory, NarouPart


class DeleteEpisode(CommitEntrypoint):
    def __init__(self, episode_id: int):
        self.episode_id = episode_id

    def execute(self, s: Session) -> EpisodeHead:
        record = common_query.get_row(s, Episode, self.episode_id)
        deleted = EpisodeHead.model_validate(record)
        # 関連は noload なので、cascade に頼らず中間テーブルを先に消す
        s.execute(delete(EpisodeCharacter).where(EpisodeCharacter.episode_id == record.id))
        s.execute(delete(NarouPart).where(NarouPart.episode_id == record.id))
        s.execute(delete(CharacterSpeech).where(CharacterSpeech.episode_id == record.id))
        s.execute(delete(EpisodeSummary).where(EpisodeSummary.episode_id == record.id))
        s.execute(delete(EpisodeTextHistory).where(EpisodeTextHistory.episode_id == record.id))
        s.delete(record)
        return deleted
