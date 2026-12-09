#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupNormRecord
from db.schema import SocialGroupNorm


class DeleteSocialGroupNorm(CommitEntrypoint):
    """ルールを消す。結びの行も消える。なくなったルールを残すなら、消さずに `end` を付ける。"""

    def __init__(self, social_group_norm_id: int):
        self.social_group_norm_id = social_group_norm_id

    def execute(self, s: Session) -> SocialGroupNormRecord:
        record = common_query.get_row(s, SocialGroupNorm, self.social_group_norm_id)
        deleted = SocialGroupNormRecord.model_validate(record)
        s.delete(record)
        return deleted
