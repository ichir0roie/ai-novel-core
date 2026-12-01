#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.episode.text_history import EpisodeTextChange, recent_changes


class ReadEpisodeTextDiffs(SessionEntrypoint):
    """話の本文の直近 `change_count` 回の直しを、新しい順に差分(unified diff)だけで返す。一番新しい直しは今の本文と比べる。
    `context_lines` は変わった行の前後に添える、変わっていない行の数。"""

    def __init__(self, episode_id: int, change_count: int = 3, context_lines: int = 0):
        self.episode_id = episode_id
        self.change_count = change_count
        self.context_lines = context_lines

    def execute(self, s: Session) -> list[EpisodeTextChange]:
        return recent_changes(s, self.episode_id, self.change_count, self.context_lines)
