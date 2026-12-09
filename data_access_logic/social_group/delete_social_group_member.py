#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupMemberRecord
from db.schema import SocialGroupMember


class DeleteSocialGroupMember(CommitEntrypoint):
    """所属を消す。役・知る相手・来歴の行も消える。抜けたことを残すなら、消さずに `end` を付ける。"""

    def __init__(self, social_group_member_id: int):
        self.social_group_member_id = social_group_member_id

    def execute(self, s: Session) -> SocialGroupMemberRecord:
        record = common_query.get_row(s, SocialGroupMember, self.social_group_member_id)
        deleted = SocialGroupMemberRecord.model_validate(record)
        s.delete(record)
        return deleted
