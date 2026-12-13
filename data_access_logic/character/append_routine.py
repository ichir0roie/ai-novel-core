#!/usr/bin/env python3
"""人物の決まった居場所(`character_routine`)の行を一つ足す。今ある行には触れない。

    AppendCharacterRoutine(character_id=5, routine=CharacterRoutineRow(location_id=8, hour_from=9, hour_to=17, text="店を開けている")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import AppendedRow, appended
from data_access_logic.character.record import CharacterRoutineRow
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.schema import Character, CharacterRoutine, Location


class AppendCharacterRoutine(CommitEntrypoint):
    def __init__(self, character_id: int, routine: CharacterRoutineRow):
        self.character_id = character_id
        self.routine = routine

    def execute(self, s: Session) -> AppendedRow:
        character = common_query.get_row(s, Character, self.character_id)
        self.check_exists(s, Location, self.routine.location_id, "location_id")
        row = CharacterRoutine(character_id=character.id)
        self.routine.write_to(row)
        s.add(row)
        return appended(s, row)
