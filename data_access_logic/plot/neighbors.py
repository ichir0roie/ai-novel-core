#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.material import Material, Timestamp
from data_access_logic.query import common_query
from db.schema import Plot


class PlotTitle(Material):
    id: int
    start: Timestamp | None = None
    name: str


class PlotNeighbors(Material):
    """同じ作品のプロットを `plot_order` で並べたときの、そのプロットのすぐ前とすぐ後のプロット。"""

    previous: PlotTitle | None = None
    next: PlotTitle | None = None


def plot_order() -> tuple:
    """作品の中のプロットの並び。start の順で、start の無いプロットは後ろに id 順(話の並び `episode_order` と同じ決まり)"""
    return (Plot.start.asc().nulls_last(), Plot.id.asc())


def neighbor_plots(s: Session, plot_id: int) -> PlotNeighbors:
    plot = common_query.get_row(s, Plot, plot_id)
    rows = s.execute(select(Plot.id, Plot.start, Plot.name)
                     .where(Plot.story_id == plot.story_id).order_by(*plot_order())).all()
    index = next(i for i, row in enumerate(rows) if row.id == plot_id)

    def title(i: int) -> PlotTitle | None:
        if not 0 <= i < len(rows):
            return None
        return PlotTitle(id=rows[i].id, start=rows[i].start, name=rows[i].name)

    return PlotNeighbors(previous=title(index - 1), next=title(index + 1))
