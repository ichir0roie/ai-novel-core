#!/usr/bin/env python3
"""人物の性別・外見・体格・口調・性格などの期間ごとの行を一つ、id で指して消す。同じ人物のほかの行には触れない。消した行を返す。
外見・体格を初めの行だけに書いた人物では、その行を消すと外見・体格も消える。

    DeleteCharacterParameter(character_parameter_id=12).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.record import CharacterParameterRow
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.schema import CharacterParameter


class DeleteCharacterParameter(CommitEntrypoint):
    def __init__(self, character_parameter_id: int):
        self.character_parameter_id = character_parameter_id

    def execute(self, s: Session) -> CharacterParameterRow:
        row = common_query.get_row(s, CharacterParameter, self.character_parameter_id)
        deleted = CharacterParameterRow.model_validate(row)
        s.delete(row)
        return deleted
