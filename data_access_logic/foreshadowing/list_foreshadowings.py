#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.foreshadowing.record import ForeshadowingPlot, ForeshadowingState, ForeshadowingStatus
from data_access_logic.query import common_query
from db.schema import Episode, Foreshadowing, Plot

_ORDER = [ForeshadowingState.OPEN, ForeshadowingState.PLANNED, ForeshadowingState.UNPLANTED, ForeshadowingState.PAID_OFF]


class ListForeshadowings(SessionEntrypoint):
    """伏線を、回収していないものから並べる。状態は持たず、張った話・回収する話に本文があるかで決める。
    `story_id` を渡すと、その作品と子孫で張るか回収するものと、その作品に付けたものだけにする。`open_only` なら回収したものを外す。"""

    def __init__(self, story_id: int | None = None, open_only: bool = False):
        self.story_id = story_id
        self.open_only = open_only

    def execute(self, s: Session) -> list[ForeshadowingStatus]:
        query = select(Foreshadowing).order_by(Foreshadowing.id)
        if self.story_id is not None:
            query = query.where(in_stories(common_query.descendant_story_ids(s, self.story_id)))
        rows = s.scalars(query).all()
        plot_ids = {id_ for row in rows for id_ in (row.planted_plot_id, row.payoff_plot_id) if id_ is not None}
        plots: dict[int | None, ForeshadowingPlot] = {}
        written: set[int | None] = set()
        for id_, name, start, episode_id, letters in s.execute(
                select(Plot.id, Plot.name, Plot.start, Episode.id, Episode.letters)
                .outerjoin(Episode, Episode.plot_id == Plot.id).where(Plot.id.in_(plot_ids))).all():
            plots[id_] = ForeshadowingPlot(id=id_, name=name, start=start, episode_id=episode_id)
            if letters:
                written.add(id_)
        found = [ForeshadowingStatus(id=row.id, name=row.name, text=row.text, state=_state(row, written),
                                     planted=plots.get(row.planted_plot_id), payoff=plots.get(row.payoff_plot_id)) for row in rows]
        return sorted((each for each in found if not self.open_only or each.state != ForeshadowingState.PAID_OFF),
                      key=lambda each: _ORDER.index(each.state))


def in_stories(story_ids: list[int]):
    plots = select(Plot.id).where(Plot.story_id.in_(story_ids))
    return or_(Foreshadowing.story_id.in_(story_ids), Foreshadowing.planted_plot_id.in_(plots), Foreshadowing.payoff_plot_id.in_(plots))


def _state(row: Foreshadowing, written: set[int | None]) -> ForeshadowingState:
    if row.planted_plot_id not in written:
        return ForeshadowingState.UNPLANTED
    if row.payoff_plot_id is None:
        return ForeshadowingState.OPEN
    return ForeshadowingState.PAID_OFF if row.payoff_plot_id in written else ForeshadowingState.PLANNED
