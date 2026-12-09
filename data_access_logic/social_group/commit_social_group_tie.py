#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.social_group.form import SocialGroupTieCreateForm
from data_access_logic.social_group.record import SocialGroupTieRecord
from data_access_logic.social_group.writing import write_tie
from db.schema import SocialGroupTie


class CommitSocialGroupTie(CommitEntrypoint):
    """群れどうしの線(同盟・敵対・取引)を一つ足す。線を知る人物は `knowers` に入れる。"""

    def __init__(self, tie: SocialGroupTieCreateForm):
        self.tie = tie

    def execute(self, s: Session) -> SocialGroupTieRecord:
        record = SocialGroupTie()
        self.tie.write_to(record)
        write_tie(s, record, self.tie)
        s.add(record)
        self.finalize(s, record)
        return SocialGroupTieRecord.model_validate(record)
