#!/usr/bin/env python3
"""人物の性別・外見・体格・口調・性格などの期間ごとの行を一つ、id で指して直す。渡した欄だけを直し、同じ人物のほかの行には触れない。
外見・口調・一人称の言い回しを直すのはこれ(`UpdateCharacter` に配列をまるごと渡さない)。行の id は `ReadCharacter` の `parameters` の各行の `id` で読む。

    UpdateCharacterParameter(character_parameter_id=12, parameter=CharacterParameterChange(tone="ぶっきらぼうで、語尾を投げる")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.form import CharacterParameterChange
from data_access_logic.character.record import CharacterParameterRow
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from db.schema import CharacterParameter


class UpdateCharacterParameter(CommitEntrypoint):
    def __init__(self, character_parameter_id: int, parameter: CharacterParameterChange):
        self.character_parameter_id = character_parameter_id
        self.parameter = parameter

    def execute(self, s: Session) -> CharacterParameterRow:
        row = common_query.get_row(s, CharacterParameter, self.character_parameter_id)
        self.parameter.write_changes_to(row)
        self.finalize(s, row)
        return CharacterParameterRow.model_validate(row)
