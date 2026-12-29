#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.form import CharacterUpdateForm
from data_access_logic.character.record import CharacterRecord
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.child_lists import replaced_histories, replaced_rows
from db.schema import Character, CharacterHistory, CharacterLocation, CharacterParameter, CharacterRoutine


class UpdateCharacter(CommitEntrypoint):

    def __init__(self, character: CharacterUpdateForm):
        self.character = character

    def execute(self, s: Session) -> CharacterRecord:
        form = self.character
        self.check_knowers(s, form)
        record = common_query.get_row(s, Character, form.id)

        if form.parameters is not None:
            record.parameters = replaced_rows(record.parameters, form.parameters, CharacterParameter)
        if form.locations is not None:
            record.locations = replaced_rows(record.locations, form.locations, CharacterLocation)
        if form.routines is not None:
            record.routines = replaced_rows(record.routines, form.routines, CharacterRoutine)
        if form.histories is not None:
            record.histories = replaced_histories(record.histories, form.histories, CharacterHistory, owner=record)
        form.write_changes_to(record)
        self.finalize(s, record)
        return CharacterRecord.model_validate(record)
