#!/usr/bin/env python3
"""群れの来歴の行を一つ足す。今ある行には触れない。知る相手を渡さなければ、だれも知らない。

    AppendSocialGroupHistory(social_group_id=3, history=SocialGroupHistoryRow(start="1200/04/01", description="港の利権を得る")).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.appending import AppendedRow, appended, check_knowers
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.record import SocialGroupHistoryRow
from db.child_lists import appended_history
from db.schema import SocialGroup, SocialGroupHistory


class AppendSocialGroupHistory(CommitEntrypoint):
    def __init__(self, social_group_id: int, history: SocialGroupHistoryRow):
        self.social_group_id = social_group_id
        self.history = history

    def execute(self, s: Session) -> AppendedRow:
        group = common_query.get_row(s, SocialGroup, self.social_group_id)
        check_knowers(s, self.history.knowers)
        row = appended_history(self.history, SocialGroupHistory)
        row.social_group_id = group.id
        s.add(row)
        return appended(s, row)
