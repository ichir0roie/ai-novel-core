#!/usr/bin/env python3
"""人物の決まった居場所の行を一つ、id で指して直す。渡した欄だけを直し、同じ人物のほかの行には触れない。
行の id は `ReadCharacter` の `routines` の各行の `id` で読む。

    UpdateCharacterRoutine(character_routine_id=30, routine=CharacterRoutineChange(hour_to=18)).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.form import CharacterRoutineChange
from data_access_logic.character.record import CharacterRoutineRow
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.schema import CharacterRoutine, Location


class UpdateCharacterRoutine(CommitEntrypoint):
    def __init__(self, character_routine_id: int, routine: CharacterRoutineChange):
        self.character_routine_id = character_routine_id
        self.routine = routine

    def execute(self, s: Session) -> CharacterRoutineRow:
        row = common_query.get_row(s, CharacterRoutine, self.character_routine_id)
        self.check_exists(s, Location, self.routine.location_id, "location_id")
        self.routine.write_changes_to(row)
        self.finalize(s, row)
        return CharacterRoutineRow.model_validate(row)
