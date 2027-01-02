#!/usr/bin/env python3
"""人物の時系列の食い違いを、行の時刻だけを比べて洗い出す。db だけで読み、AI は使わない。

    CheckTimeline(story_id=3).show()

- 生まれる前・没後に登場するプロット(話の付かないプロットも見る。名前だけ出る人物は見ない)
- 時間の重なる二つの話に、同じ人物が登場する

食い違いが誤りとは限らない(回想・死者の登場・一つの場面を二話に分けた話)。決めるのは読む人。`story_id` を渡すと、その作品と子孫のプロットだけを見る。
"""
from __future__ import annotations

from collections import defaultdict

from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.material import Timestamp
from data_access_logic.query import common_query
from db.schema import Character, Episode, Plot, PlotCharacter
from db.stamp import Stamp


class NamedRow(BaseModel):
    id: int
    name: str


class TimedPlot(NamedRow):
    episode_id: int | None
    start: Timestamp
    end: Timestamp | None
    location_id: int | None


class LifespanConflict(BaseModel):
    character: NamedRow
    birth: Timestamp | None
    death: Timestamp | None
    plot: TimedPlot


class OverlapConflict(BaseModel):
    first: TimedPlot
    second: TimedPlot
    # 二つの話の場所が同じか。違えば、同じ時刻に二か所にいる
    same_location: bool
    characters: list[NamedRow]


class TimelineConflicts(BaseModel):
    lifespan: list[LifespanConflict]
    overlaps: list[OverlapConflict]


class CheckTimeline(SessionEntrypoint):
    def __init__(self, story_id: int | None = None):
        self.story_id = story_id

    def execute(self, s: Session) -> TimelineConflicts:
        in_story = [] if self.story_id is None else [Plot.story_id.in_(common_query.descendant_story_ids(s, self.story_id))]
        return TimelineConflicts(lifespan=self._lifespan(s, in_story), overlaps=self._overlaps(s, in_story))

    @staticmethod
    def _lifespan(s: Session, in_story: list) -> list[LifespanConflict]:
        rows = s.execute(
            select(Plot.id, Plot.name, Episode.id.label("episode_id"), Plot.start, Plot.end, Plot.location_id,
                   Character.id.label("character_id"), Character.name.label("character_name"),
                   Character.start.label("birth"), Character.end.label("death"))
            .join(PlotCharacter, PlotCharacter.plot_id == Plot.id).join(Character, Character.id == PlotCharacter.character_id)
            .outerjoin(Episode, Episode.plot_id == Plot.id)
            .where(Plot.start.is_not(None), PlotCharacter.mentioned.is_(False), *in_story,
                   or_(func.coalesce(Plot.end, Plot.start) < Character.start, Plot.start > Character.end))
            .order_by(Plot.start, Plot.id, Character.id)).all()
        return [LifespanConflict(
            character=NamedRow(id=row.character_id, name=row.character_name), birth=row.birth, death=row.death,
            plot=TimedPlot(id=row.id, name=row.name, episode_id=row.episode_id, start=row.start, end=row.end, location_id=row.location_id))
            for row in rows]

    @staticmethod
    def _overlaps(s: Session, in_story: list) -> list[OverlapConflict]:
        plots = [TimedPlot(id=row.id, name=row.name, episode_id=row.episode_id, start=row.start, end=row.end, location_id=row.location_id)
                 for row in s.execute(
                     select(Plot.id, Plot.name, Episode.id.label("episode_id"), Plot.start, Plot.end, Plot.location_id)
                     .join(Episode, Episode.plot_id == Plot.id).where(Plot.start.is_not(None), *in_story)
                     .order_by(Plot.start, Plot.id)).all()]
        cast: dict[int, dict[int, str]] = defaultdict(dict)
        for plot_id, character_id, name in s.execute(
                select(PlotCharacter.plot_id, Character.id, Character.name).join(Character, Character.id == PlotCharacter.character_id)
                .where(PlotCharacter.mentioned.is_(False), PlotCharacter.plot_id.in_([plot.id for plot in plots]))).all():
            cast[plot_id][character_id] = name
        found = []
        for i, first in enumerate(plots):
            for second in plots[i + 1:]:
                if not _overlap(first.start, first.end, second.start):
                    break
                shared = sorted(cast[first.id].keys() & cast[second.id].keys())
                if shared:
                    found.append(OverlapConflict(
                        first=first, second=second,
                        same_location=first.location_id is not None and first.location_id == second.location_id,
                        characters=[NamedRow(id=id_, name=cast[first.id][id_]) for id_ in shared]))
        return found


def _overlap(start: Stamp, end: Stamp | None, later_start: Stamp) -> bool:
    """`start` の順に並んだ二つの話が重なるか。前の話の終わりと次の話の始まりが同じなのは、続いているだけ。"""
    return later_start < end if end is not None else later_start == start
