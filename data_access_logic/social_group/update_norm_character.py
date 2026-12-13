#!/usr/bin/env python3
"""ルールと人物の結びの行を一つ、id で指して直す。渡した欄だけを直し、同じルールのほかの結びには触れない。
縛りが解けた・受け止め方が変わったときは `end` を付け、変わった後の結びを `AppendSocialGroupNormCharacter` で足す。
行の id はルールの `characters` の各行の `id` で読む。

    UpdateSocialGroupNormCharacter(social_group_norm_character_id=15, character=SocialGroupNormCharacterChange(fidelity="低")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.checks import check_bindings
from data_access_logic.social_group.form import SocialGroupNormCharacterChange
from data_access_logic.social_group.record import SocialGroupNormCharacterRow
from db.schema import Character, SocialGroupNorm, SocialGroupNormCharacter


class UpdateSocialGroupNormCharacter(CommitEntrypoint):
    def __init__(self, social_group_norm_character_id: int, character: SocialGroupNormCharacterChange):
        self.social_group_norm_character_id = social_group_norm_character_id
        self.character = character

    def execute(self, s: Session) -> SocialGroupNormCharacterRow:
        row = common_query.get_row(s, SocialGroupNormCharacter, self.social_group_norm_character_id)
        self.check_exists(s, Character, self.character.character_id, "character_id")
        self.character.write_changes_to(row)
        self.finalize(s, row)
        check_bindings(s.get_one(SocialGroupNorm, row.social_group_norm_id).characters)
        return SocialGroupNormCharacterRow.model_validate(row)
