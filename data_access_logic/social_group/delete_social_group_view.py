#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupViewRecord
from db.schema import SocialGroupView


class DeleteSocialGroupView(CommitEntrypoint):
    """外からの見方を消す。"""

    def __init__(self, social_group_view_id: int):
        self.social_group_view_id = social_group_view_id

    def execute(self, s: Session) -> SocialGroupViewRecord:
        record = common_query.get_row(s, SocialGroupView, self.social_group_view_id)
        deleted = SocialGroupViewRecord.model_validate(record)
        s.delete(record)
        return deleted
