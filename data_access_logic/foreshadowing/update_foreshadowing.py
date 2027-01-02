#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.foreshadowing.form import ForeshadowingUpdateForm
from data_access_logic.foreshadowing.record import ForeshadowingRecord
from data_access_logic.query import common_query
from db.schema import Foreshadowing, Plot, Story


class UpdateForeshadowing(CommitEntrypoint):
    """伏線を直す。渡した欄だけを書く。"""

    def __init__(self, foreshadowing: ForeshadowingUpdateForm):
        self.foreshadowing = foreshadowing

    def execute(self, s: Session) -> ForeshadowingRecord:
        form = self.foreshadowing
        self.check_exists(s, Story, form.story_id, "story_id")
        self.check_exists(s, Plot, form.planted_plot_id, "planted_plot_id")
        self.check_exists(s, Plot, form.payoff_plot_id, "payoff_plot_id")
        record = common_query.get_row(s, Foreshadowing, form.id)
        form.write_changes_to(record)
        self.finalize(s, record)
        return ForeshadowingRecord.model_validate(record)
