#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.social_group.form import SocialGroupNormCreateForm
from data_access_logic.social_group.record import SocialGroupNormRecord
from data_access_logic.social_group.writing import write_norm
from db.schema import SocialGroupNorm


class CommitSocialGroupNorm(CommitEntrypoint):
    """群れのルールを一つ足す。縛られる人物と忠実度は `characters` に入れる(行の無い人物には掛からない)。"""

    def __init__(self, norm: SocialGroupNormCreateForm):
        self.norm = norm

    def execute(self, s: Session) -> SocialGroupNormRecord:
        record = SocialGroupNorm()
        self.norm.write_to(record)
        write_norm(s, record, self.norm)
        s.add(record)
        self.finalize(s, record)
        return SocialGroupNormRecord.model_validate(record)
