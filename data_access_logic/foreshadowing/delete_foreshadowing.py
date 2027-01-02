#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.foreshadowing.record import ForeshadowingRecord
from data_access_logic.query import common_query
from db.schema import Foreshadowing


class DeleteForeshadowing(CommitEntrypoint):
    """伏線を一つ消す(使うのをやめたとき)。消した行を返す。"""

    def __init__(self, foreshadowing_id: int):
        self.foreshadowing_id = foreshadowing_id

    def execute(self, s: Session) -> ForeshadowingRecord:
        record = common_query.get_row(s, Foreshadowing, self.foreshadowing_id)
        deleted = ForeshadowingRecord.model_validate(record)
        s.delete(record)
        return deleted
