#!/usr/bin/env python3
"""プロットから登場人物・名前だけ出る人物・その筋で動く群れ・親のプロットの結びを外す(人物・群れ・プロットそのものは消さない)。
渡さなかった結びには触れない。結んでいない相手は飛ばす。返すのは外したあとのプロット。

    UnlinkPlot(plot_id=120, character_ids=[5]).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint, record_of
from data_access_logic.plot.cast import remove_characters, remove_social_groups
from data_access_logic.plot.chain import remove_parents
from data_access_logic.plot.record import PlotRecord
from data_access_logic.query import common_query
from db.schema import Plot


class UnlinkPlot(CommitEntrypoint):
    def __init__(self, plot_id: int, character_ids: list[int] | None = None, mentioned_character_ids: list[int] | None = None,
                 social_group_ids: list[int] | None = None, parent_plot_ids: list[int] | None = None):
        self.plot_id = plot_id
        self.character_ids = character_ids or []
        self.mentioned_character_ids = mentioned_character_ids or []
        self.social_group_ids = social_group_ids or []
        self.parent_plot_ids = parent_plot_ids or []

    def execute(self, s: Session) -> PlotRecord:
        plot = common_query.get_row(s, Plot, self.plot_id)
        remove_characters(s, plot.id, self.character_ids, mentioned=False)
        remove_characters(s, plot.id, self.mentioned_character_ids, mentioned=True)
        remove_social_groups(s, plot.id, self.social_group_ids)
        remove_parents(s, plot.id, self.parent_plot_ids)
        return record_of(s, PlotRecord, plot)
