#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupRecord
from db.schema import SocialGroup, SocialGroupMember, SocialGroupNorm, SocialGroupParent, SocialGroupTie, SocialGroupView


class DeleteSocialGroup(CommitEntrypoint):
    """群れを消す。上下・来歴に加え、この群れの所属・ルール(と結び)・線・見方の行と、この群れを親にした行も消す。
    なくなった群れを残しておくなら、消さずに `end` を付ける(`UpdateSocialGroup`)。"""

    def __init__(self, social_group_id: int):
        self.social_group_id = social_group_id

    def execute(self, s: Session) -> SocialGroupRecord:
        record = common_query.get_row(s, SocialGroup, self.social_group_id)
        deleted = SocialGroupRecord.model_validate(record)
        group_id = record.id
        # 子の行(役・知る相手・来歴・結び)ごと cascade で消えるよう一行ずつ消す
        for model, where in (
                (SocialGroupParent, SocialGroupParent.parent_social_group_id == group_id),
                (SocialGroupMember, SocialGroupMember.social_group_id == group_id),
                (SocialGroupNorm, SocialGroupNorm.social_group_id == group_id),
                (SocialGroupTie, or_(SocialGroupTie.social_group_1_id == group_id, SocialGroupTie.social_group_2_id == group_id)),
                (SocialGroupView, SocialGroupView.social_group_id == group_id)):
            for row in s.scalars(select(model).where(where)).all():
                s.delete(row)
        s.delete(record)
        return deleted
