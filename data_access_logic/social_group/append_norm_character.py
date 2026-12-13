#!/usr/bin/env python3
"""ルールと人物の結び(`social_group_norm_character`)の行を一つ足す。今ある結びには触れない。群れに入った人物を、今の成員と同じ
ルールで縛るのに使う(`UpdateSocialGroupNorm` に今の結びをまるごと渡さない)。同じ人物の結びと期間が重なれば止まる。

    AppendSocialGroupNormCharacter(social_group_norm_id=4, character=SocialGroupNormCharacterRow(character_id=12, start="1200")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import AppendedRow, appended
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.checks import check_bindings
from data_access_logic.social_group.record import SocialGroupNormCharacterRow
from db.schema import Character, SocialGroupNorm, SocialGroupNormCharacter


class AppendSocialGroupNormCharacter(CommitEntrypoint):
    def __init__(self, social_group_norm_id: int, character: SocialGroupNormCharacterRow):
        self.social_group_norm_id = social_group_norm_id
        self.character = character

    def execute(self, s: Session) -> AppendedRow:
        norm = common_query.get_row(s, SocialGroupNorm, self.social_group_norm_id)
        self.check_exists(s, Character, self.character.character_id, "character_id")
        row = SocialGroupNormCharacter()
        self.character.write_to(row)
        norm.characters.append(row)
        check_bindings(norm.characters)
        return appended(s, row)
