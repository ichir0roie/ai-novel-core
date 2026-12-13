#!/usr/bin/env python3
"""ルールと人物の結びの行を一つ、id で指して消す。同じルールのほかの結びには触れない。消した行を返す。
縛りが解けたことを残すなら、消さずに `UpdateSocialGroupNormCharacter` で `end` を付ける。

    DeleteSocialGroupNormCharacter(social_group_norm_character_id=15).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupNormCharacterRow
from db.schema import SocialGroupNormCharacter


class DeleteSocialGroupNormCharacter(CommitEntrypoint):
    def __init__(self, social_group_norm_character_id: int):
        self.social_group_norm_character_id = social_group_norm_character_id

    def execute(self, s: Session) -> SocialGroupNormCharacterRow:
        row = common_query.get_row(s, SocialGroupNormCharacter, self.social_group_norm_character_id)
        deleted = SocialGroupNormCharacterRow.model_validate(row)
        s.delete(row)
        return deleted
