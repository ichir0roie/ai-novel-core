#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.foreshadowing.form import ForeshadowingCreateForm
from data_access_logic.foreshadowing.record import ForeshadowingRecord
from db.schema import Foreshadowing, Plot, Story


class CommitForeshadowing(CommitEntrypoint):
    """伏線を一つ足す。"""

    def __init__(self, foreshadowing: ForeshadowingCreateForm):
        self.foreshadowing = foreshadowing

    def execute(self, s: Session) -> ForeshadowingRecord:
        form = self.foreshadowing
        self.check_exists(s, Story, form.story_id, "story_id")
        self.check_exists(s, Plot, form.planted_plot_id, "planted_plot_id")
        self.check_exists(s, Plot, form.payoff_plot_id, "payoff_plot_id")
        record = Foreshadowing()
        form.write_to(record)
        s.add(record)
        self.finalize(s, record)
        return ForeshadowingRecord.model_validate(record)
