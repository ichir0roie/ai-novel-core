#!/usr/bin/env python3
"""群れ一つの時期ごとの動き。GUI の群れの木(`/groups`)で群れを押したときの横の欄が出す。

群れの動きは三つの行に分けて持つ。この処理はそれを時刻の順に並べて返すだけで、書かない。
- 来歴(`social_group_history`): 起きたこと・決めたこと(群れの狙いも)。知る相手の成員は、それを知って動く
- ルール(`social_group_norm`): 成員を縛る決まり。結んだ人物だけが縛られる
- プロット(`plot_social_group` で群れを結んだもの): 作者の段取り。人物役・人物モードには渡らない
"""
from __future__ import annotations

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from data_access_logic.material import Timestamp
from data_access_logic.query import common_query
from db.schema import Character, Plot, PlotSocialGroup, SocialGroup, SocialGroupHistory, SocialGroupNorm


class TimelineHistory(BaseModel):
    history_id: int
    start: Timestamp | None
    description: str
    # 知る相手の名前(知る相手の行の順)
    knowers: list[str]


class TimelineNorm(BaseModel):
    norm_id: int
    kind: str
    text: str
    start: Timestamp | None
    end: Timestamp | None


class TimelinePlot(BaseModel):
    plot_id: int
    name: str
    start: Timestamp | None
    end: Timestamp | None
    # プロットから作った話(あれば)
    episode_id: int | None
    link: str


class GroupTimeline(BaseModel):
    group_id: int
    name: str
    kind: str
    link: str
    # 群れの筋書き(作者だけが読む)
    plot: str | None
    # 時刻の早い順。時刻の無い行は後ろに id 順
    histories: list[TimelineHistory]
    norms: list[TimelineNorm]
    plots: list[TimelinePlot]


def group_timeline(s: Session, social_group_id: int) -> GroupTimeline:
    group = common_query.get_row(s, SocialGroup, social_group_id)
    histories = s.scalars(
        select(SocialGroupHistory).where(SocialGroupHistory.social_group_id == group.id)
        .order_by(SocialGroupHistory.start.asc().nulls_last(), SocialGroupHistory.id)).all()
    knower_ids = {knower.knower_id for history in histories for knower in history.knowers}
    names = {character.id: character.name for character in s.scalars(
        select(Character).where(Character.id.in_(knower_ids))).all()}
    norms = s.scalars(
        select(SocialGroupNorm).where(SocialGroupNorm.social_group_id == group.id)
        .order_by(SocialGroupNorm.start.asc().nulls_first(), SocialGroupNorm.id)).all()
    plots = s.scalars(
        select(Plot).join(PlotSocialGroup, PlotSocialGroup.plot_id == Plot.id)
        .where(PlotSocialGroup.social_group_id == group.id).options(selectinload(Plot.episode))
        .order_by(Plot.start.asc().nulls_last(), Plot.id).execution_options(populate_existing=True)).all()
    return GroupTimeline(
        group_id=group.id, name=group.name, kind=group.kind, link=f"/tables/social_group/{group.id}", plot=group.plot,
        histories=[TimelineHistory(history_id=history.id, start=history.start, description=history.description,
                                   knowers=[names[knower.knower_id] for knower in history.knowers])
                   for history in histories],
        norms=[TimelineNorm(norm_id=norm.id, kind=norm.kind, text=norm.text, start=norm.start, end=norm.end)
               for norm in norms],
        plots=[TimelinePlot(plot_id=plot.id, name=plot.name, start=plot.start, end=plot.end,
                            episode_id=None if plot.episode is None else plot.episode.id, link=f"/tables/plot/{plot.id}")
               for plot in plots])
