#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.form import CharacterRelationUpdateForm
from data_access_logic.character.record import CharacterRelationRecord
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.child_lists import replaced_knowers, replaced_rows
from db.schema import Character, CharacterRelation, CharacterRelationHistory, CharacterRelationKnower


class UpdateCharacterRelation(CommitEntrypoint):

    def __init__(self, relation: CharacterRelationUpdateForm):
        self.relation = relation

    def execute(self, s: Session) -> CharacterRelationRecord:
        record = common_query.get_row(s, CharacterRelation, self.relation.id)
        self.check_exists(s, Character, self.relation.character_1_id, "character_1_id")
        self.check_exists(s, Character, self.relation.character_2_id, "character_2_id")

        self.relation.write_changes_to(record)
        if self.relation.histories is not None:
            record.histories = replaced_rows(record.histories, self.relation.histories, CharacterRelationHistory)
        if self.relation.knowers is not None:
            record.knowers = replaced_knowers(record.knowers, self.relation.knowers, CharacterRelationKnower)
        if record.character_1_id == record.character_2_id:
            raise ValueError("character_1_id と character_2_id は別の人物")
        self.finalize(s, record)
        return CharacterRelationRecord.model_validate(record)
