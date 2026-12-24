#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.episode.ruby import RubiedText, rubied_episode


class ReadRubiedText(SessionEntrypoint):
    """話の本文に出る名前へ、人物・群れ・場所・アイデアの読みからルビを付けた文を返す。db には書かない
    (確かめてから `ReviseEpisode` で確定する。画面は返った文を本文の欄に入れ、保存は人がする)。
    `text` を渡せば、db の本文の代わりにその文(書きかけの本文)に付ける。"""

    def __init__(self, episode_id: int, text: str | None = None):
        self.episode_id = episode_id
        self.text = text

    def execute(self, s: Session) -> RubiedText:
        return rubied_episode(s, self.episode_id, self.text)
