#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.social_group.form import SocialGroupViewCreateForm
from data_access_logic.social_group.record import SocialGroupViewRecord
from db.schema import Character, SocialGroup, SocialGroupView


class CommitSocialGroupView(CommitEntrypoint):
    """成員でない人物が、群れをどの名で知り、どう見ているかを一つ足す。"""

    def __init__(self, view: SocialGroupViewCreateForm):
        self.view = view

    def execute(self, s: Session) -> SocialGroupViewRecord:
        self.check_exists(s, Character, self.view.character_id, "character_id")
        self.check_exists(s, SocialGroup, self.view.social_group_id, "social_group_id")
        record = SocialGroupView()
        self.view.write_to(record)
        s.add(record)
        self.finalize(s, record)
        return SocialGroupViewRecord.model_validate(record)
