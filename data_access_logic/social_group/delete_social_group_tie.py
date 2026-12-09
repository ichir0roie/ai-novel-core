#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupTieRecord
from db.schema import SocialGroupTie


class DeleteSocialGroupTie(CommitEntrypoint):
    """線を消す。知る相手の行も消える。"""

    def __init__(self, social_group_tie_id: int):
        self.social_group_tie_id = social_group_tie_id

    def execute(self, s: Session) -> SocialGroupTieRecord:
        record = common_query.get_row(s, SocialGroupTie, self.social_group_tie_id)
        deleted = SocialGroupTieRecord.model_validate(record)
        s.delete(record)
        return deleted
