#!/usr/bin/env python3
"""所属の役と序列の行を一つ、id で指して消す。同じ所属のほかの行には触れない。消した行を返す。
役を離れたことを残すなら、消さずに `UpdateSocialGroupMemberTerm` で `end` を付ける。

    DeleteSocialGroupMemberTerm(social_group_member_term_id=11).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupMemberTermRow
from db.schema import SocialGroupMemberTerm


class DeleteSocialGroupMemberTerm(CommitEntrypoint):
    def __init__(self, social_group_member_term_id: int):
        self.social_group_member_term_id = social_group_member_term_id

    def execute(self, s: Session) -> SocialGroupMemberTermRow:
        row = common_query.get_row(s, SocialGroupMemberTerm, self.social_group_member_term_id)
        deleted = SocialGroupMemberTermRow.model_validate(row)
        s.delete(row)
        return deleted
