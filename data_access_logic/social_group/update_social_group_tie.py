#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.form import SocialGroupTieUpdateForm
from data_access_logic.social_group.record import SocialGroupTieRecord
from data_access_logic.social_group.writing import write_tie
from db.schema import SocialGroupTie


class UpdateSocialGroupTie(CommitEntrypoint):
    """線を直す。渡した欄だけを直し、`knowers` は渡せばまるごと置き換える。"""

    def __init__(self, tie: SocialGroupTieUpdateForm):
        self.tie = tie

    def execute(self, s: Session) -> SocialGroupTieRecord:
        record = common_query.get_row(s, SocialGroupTie, self.tie.id)
        self.tie.write_changes_to(record)
        write_tie(s, record, self.tie)
        self.finalize(s, record)
        return SocialGroupTieRecord.model_validate(record)
