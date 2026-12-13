#!/usr/bin/env python3
"""群れの来歴の行を一つ、id で指して直す。渡した欄だけを直し、同じ群れのほかの行には触れない。
行の id は群れの `histories` の各行の `id` で読む。

    UpdateSocialGroupHistory(history_id=40, history=SocialGroupHistoryChange(description="港の利権を失う")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import check_knowers
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.form import SocialGroupHistoryChange
from data_access_logic.social_group.record import SocialGroupHistoryRow
from db.child_lists import changed_history
from db.schema import SocialGroupHistory


class UpdateSocialGroupHistory(CommitEntrypoint):
    def __init__(self, history_id: int, history: SocialGroupHistoryChange):
        self.history_id = history_id
        self.history = history

    def execute(self, s: Session) -> SocialGroupHistoryRow:
        row = common_query.get_row(s, SocialGroupHistory, self.history_id)
        check_knowers(s, self.history.knowers)
        changed_history(row, self.history)
        self.finalize(s, row)
        return SocialGroupHistoryRow.model_validate(row)
