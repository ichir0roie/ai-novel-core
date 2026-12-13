#!/usr/bin/env python3
"""人物の居場所の行を一つ、id で指して消す。同じ人物のほかの行には触れない。消した行を返す。
移ったのなら、消さずに `UpdateCharacterLocation` で `end` を付ける。誤って足した行を取り消すのに使う。

    DeleteCharacterLocation(character_location_id=21).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.record import CharacterLocationRecord
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.schema import CharacterLocation


class DeleteCharacterLocation(CommitEntrypoint):
    def __init__(self, character_location_id: int):
        self.character_location_id = character_location_id

    def execute(self, s: Session) -> CharacterLocationRecord:
        row = common_query.get_row(s, CharacterLocation, self.character_location_id)
        deleted = CharacterLocationRecord.model_validate(row)
        s.delete(row)
        return deleted
