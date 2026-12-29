#!/usr/bin/env python3
"""人物の性別・外見・体格・口調・性格などの期間ごとの行(`character_parameter`)を一つ足す。今ある行には触れない。
行は `start` から先ずっと効き、空の欄はこの行では決めない(前の行の値のまま)。外見・口調が変わった時刻から先だけを変えるのに使う。

    AppendCharacterParameter(character_id=5, parameter=CharacterParameterRow(start="1200/04/01", tone="語尾を伸ばさなくなる")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import AppendedRow, appended
from data_access_logic.character.record import CharacterParameterRow
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.schema import Character, CharacterParameter


class AppendCharacterParameter(CommitEntrypoint):
    def __init__(self, character_id: int, parameter: CharacterParameterRow):
        self.character_id = character_id
        self.parameter = parameter

    def execute(self, s: Session) -> AppendedRow:
        character = common_query.get_row(s, Character, self.character_id)
        row = CharacterParameter(character_id=character.id)
        self.parameter.write_to(row)
        s.add(row)
        return appended(s, row)
