#!/usr/bin/env python3
"""群れの来歴の行を一つ、id で指して消す。知る相手の行も消える。同じ群れのほかの行には触れない。消した行を返す。

    DeleteSocialGroupHistory(history_id=40).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupHistoryRow
from db.schema import SocialGroupHistory


class DeleteSocialGroupHistory(CommitEntrypoint):
    def __init__(self, history_id: int):
        self.history_id = history_id

    def execute(self, s: Session) -> SocialGroupHistoryRow:
        row = common_query.get_row(s, SocialGroupHistory, self.history_id)
        deleted = SocialGroupHistoryRow.model_validate(row)
        s.delete(row)
        return deleted
