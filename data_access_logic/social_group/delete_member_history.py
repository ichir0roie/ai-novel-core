#!/usr/bin/env python3
"""所属の来歴の行を一つ、id で指して消す。知る相手の行も消える。同じ所属のほかの行には触れない。消した行を返す。

    DeleteSocialGroupMemberHistory(history_id=50).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupMemberHistoryRow
from db.schema import SocialGroupMemberHistory


class DeleteSocialGroupMemberHistory(CommitEntrypoint):
    def __init__(self, history_id: int):
        self.history_id = history_id

    def execute(self, s: Session) -> SocialGroupMemberHistoryRow:
        row = common_query.get_row(s, SocialGroupMemberHistory, self.history_id)
        deleted = SocialGroupMemberHistoryRow.model_validate(row)
        s.delete(row)
        return deleted
