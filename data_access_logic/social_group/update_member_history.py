#!/usr/bin/env python3
"""所属の来歴の行を一つ、id で指して直す。渡した欄だけを直し、同じ所属のほかの行には触れない。
行の id は所属の `histories` の各行の `id` で読む。

    UpdateSocialGroupMemberHistory(history_id=50, history=SocialGroupMemberHistoryChange(kind="背き")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import check_knowers
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.form import SocialGroupMemberHistoryChange
from data_access_logic.social_group.record import SocialGroupMemberHistoryRow
from db.child_lists import changed_history
from db.schema import SocialGroupMemberHistory


class UpdateSocialGroupMemberHistory(CommitEntrypoint):
    def __init__(self, history_id: int, history: SocialGroupMemberHistoryChange):
        self.history_id = history_id
        self.history = history

    def execute(self, s: Session) -> SocialGroupMemberHistoryRow:
        row = common_query.get_row(s, SocialGroupMemberHistory, self.history_id)
        check_knowers(s, self.history.knowers)
        changed_history(row, self.history)
        self.finalize(s, row)
        return SocialGroupMemberHistoryRow.model_validate(row)
