#!/usr/bin/env python3
"""人物の決まった居場所の行を一つ、id で指して消す。同じ人物のほかの行には触れない。消した行を返す。
決まりが終わったのなら、消さずに `UpdateCharacterRoutine` で `end` を付ける。

    DeleteCharacterRoutine(character_routine_id=30).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.record import CharacterRoutineRow
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.schema import CharacterRoutine


class DeleteCharacterRoutine(CommitEntrypoint):
    def __init__(self, character_routine_id: int):
        self.character_routine_id = character_routine_id

    def execute(self, s: Session) -> CharacterRoutineRow:
        row = common_query.get_row(s, CharacterRoutine, self.character_routine_id)
        deleted = CharacterRoutineRow.model_validate(row)
        s.delete(row)
        return deleted
