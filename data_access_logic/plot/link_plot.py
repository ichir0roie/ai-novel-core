#!/usr/bin/env python3
"""プロットに登場人物・名前だけ出る人物・その筋で動く群れ・親のプロットを足して結ぶ。今ある結びには触れない
(`CommitPlot` のように今の結びもまるごと渡さなくてよい)。もう結んである相手は飛ばし、名前だけ出る人物を登場人物に足せば
登場人物の行に変える。返すのは結んだあとのプロット。

    LinkPlot(plot_id=120, character_ids=[5], mentioned_character_ids=[9]).show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint, record_of
from data_access_logic.plot.cast import add_characters, add_mentions, add_social_groups
from data_access_logic.plot.chain import add_parents, check_parents
from data_access_logic.plot.record import PlotRecord
from data_access_logic.query import common_query
from db.schema import Character, Plot, SocialGroup


class LinkPlot(CommitEntrypoint):
    def __init__(self, plot_id: int, character_ids: list[int] | None = None, mentioned_character_ids: list[int] | None = None,
                 social_group_ids: list[int] | None = None, parent_plot_ids: list[int] | None = None):
        self.plot_id = plot_id
        self.character_ids = character_ids or []
        self.mentioned_character_ids = mentioned_character_ids or []
        self.social_group_ids = social_group_ids or []
        self.parent_plot_ids = parent_plot_ids or []

    def execute(self, s: Session) -> PlotRecord:
        plot = common_query.get_row(s, Plot, self.plot_id)
        for character_id in [*self.character_ids, *self.mentioned_character_ids]:
            self.check_exists(s, Character, character_id, "character_id")
        for group_id in self.social_group_ids:
            self.check_exists(s, SocialGroup, group_id, "social_group_ids")
        for parent_id in self.parent_plot_ids:
            self.check_exists(s, Plot, parent_id, "parent_plot_ids")
        add_characters(s, plot.id, self.character_ids)
        add_mentions(s, plot.id, self.mentioned_character_ids)
        add_social_groups(s, plot.id, self.social_group_ids)
        add_parents(s, plot.id, self.parent_plot_ids)
        return record_of(s, PlotRecord, plot)

    def verify(self, s: Session) -> None:
        if self.parent_plot_ids:
            check_parents(s, self.plot_id)
