#!/usr/bin/env python3
"""群れの上下の行を一つ、id で指して消す。同じ群れのほかの行には触れない。消した行を返す。
離れたことを残すなら、消さずに `UpdateSocialGroupParent` で `end` を付ける。

    DeleteSocialGroupParent(social_group_parent_id=7).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupParentRow
from db.schema import SocialGroupParent


class DeleteSocialGroupParent(CommitEntrypoint):
    def __init__(self, social_group_parent_id: int):
        self.social_group_parent_id = social_group_parent_id

    def execute(self, s: Session) -> SocialGroupParentRow:
        row = common_query.get_row(s, SocialGroupParent, self.social_group_parent_id)
        deleted = SocialGroupParentRow.model_validate(row)
        s.delete(row)
        return deleted
