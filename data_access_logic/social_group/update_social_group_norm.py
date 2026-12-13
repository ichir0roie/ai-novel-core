#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.query import common_query
from data_access_logic.social_group.form import SocialGroupNormUpdateForm
from data_access_logic.social_group.record import SocialGroupNormRecord
from data_access_logic.social_group.writing import write_norm
from db.schema import SocialGroupNorm


class UpdateSocialGroupNorm(CommitEntrypoint):
    """ルールを直す。言い回しの直しはこの行を直す(閉じて足さない)。`characters` は渡せばまるごと置き換える
    (一人だけ結ぶ・直す・外すなら `AppendSocialGroupNormCharacter` などの行ごとの入口)。"""

    def __init__(self, norm: SocialGroupNormUpdateForm):
        self.norm = norm

    def execute(self, s: Session) -> SocialGroupNormRecord:
        record = common_query.get_row(s, SocialGroupNorm, self.norm.id)
        self.norm.write_changes_to(record)
        write_norm(s, record, self.norm)
        self.finalize(s, record)
        return SocialGroupNormRecord.model_validate(record)
