#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.form import SocialGroupViewUpdateForm
from data_access_logic.social_group.record import SocialGroupViewRecord
from db.schema import Character, SocialGroup, SocialGroupView


class UpdateSocialGroupView(CommitEntrypoint):
    """外からの見方を直す。渡した欄だけを直す。"""

    def __init__(self, view: SocialGroupViewUpdateForm):
        self.view = view

    def execute(self, s: Session) -> SocialGroupViewRecord:
        self.check_exists(s, Character, self.view.character_id, "character_id")
        self.check_exists(s, SocialGroup, self.view.social_group_id, "social_group_id")
        record = common_query.get_row(s, SocialGroupView, self.view.id)
        self.view.write_changes_to(record)
        self.finalize(s, record)
        return SocialGroupViewRecord.model_validate(record)
