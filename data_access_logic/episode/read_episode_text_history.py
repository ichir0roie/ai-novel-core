#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.episode.text_history import EpisodeTextVersion, recent_versions


class ReadEpisodeTextHistory(SessionEntrypoint):
    """話の本文の履歴を、新しい順に `version_count` 件読む。一件は、直す前の本文と、それを直した時刻。今の本文は含まない。"""

    def __init__(self, episode_id: int, version_count: int = 3):
        self.episode_id = episode_id
        self.version_count = version_count

    def execute(self, s: Session) -> list[EpisodeTextVersion]:
        return recent_versions(s, self.episode_id, self.version_count)
