#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.plot.record import PlotRecord
from data_access_logic.query import common_query
from db.schema import Plot, Story
from db.stamp import Stamp


class ReadPlots(SessionEntrypoint):
    """作品(章と子孫)のプロットを、時刻の順(時刻の無いものは後ろに id 順)に読む。`since`・`until` を渡せば、その期間に掛かるものだけ。"""

    def __init__(self, story_id: int, since: Stamp | str | None = None, until: Stamp | str | None = None):
        self.story_id = story_id
        self.since = since
        self.until = until

    def execute(self, s: Session) -> list[PlotRecord]:
        common_query.get_row(s, Story, self.story_id)
        query = (select(Plot).where(Plot.story_id.in_(common_query.descendant_story_ids(s, self.story_id)))
                 .options(selectinload(Plot.plot_characters), selectinload(Plot.episodes))
                 .order_by(Plot.start.asc().nulls_last(), Plot.id).execution_options(populate_existing=True))
        if self.until is not None:
            query = query.where(Plot.start <= common_query.span(self.until)[1])
        if self.since is not None:
            query = query.where(func.coalesce(Plot.end, Plot.start) >= common_query.span(self.since)[0])
        return [PlotRecord.model_validate(plot) for plot in s.scalars(query).all()]
