"""話・プロットに出てきたアイデアの呼び名・場所の来歴を挙げ、登場人物のうち知った人物を知る相手に書く。

知っていることだけを足す。知らないことは確かめず、どこにも書かない。回すのは、話・プロットを指して頼まれたとき
(話を締めたあと・プロットを書いたあと・作者に頼まれたとき)だけ。
- アイデアの呼び名: プロット(話なら本文も)に本質の名前か呼び名が出るアイデアの、終わりの時刻に効き、プロットの場所で効く行
- 場所の来歴: プロットの場所と、プロット(話なら本文も)に名前の出る場所の、終わりの時刻までに起きた行
"""
from __future__ import annotations

import logging

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from data_access_logic import constants
from data_access_logic.episode.material import load_episode
from data_access_logic.idea.models import normalized
from data_access_logic.character.cast import age_at
from data_access_logic.knowledge.models import CastMember, KnowableRow, KnowledgeTargets, NewKnower, Residence
from data_access_logic.plot import cast
from data_access_logic.query import common_query
from data_access_logic.query.period import dated_alive_at
from db.schema import (
    CharacterLocation, Idea, IdeaHistory, IdeaHistoryKnower, Location, LocationHistory, LocationHistoryKnower, Plot, PlotCharacter,
)
from db.stamp import Stamp

logger = logging.getLogger(__name__)

# 一字の名前は、ほかの語の一部に当たりすぎる
_MIN_NAME_LETTERS = 2


def _mentioned(text: str, names: list[str | None]) -> bool:
    return any(len(name) >= _MIN_NAME_LETTERS and name in text
               for name in (normalized(name or "") for name in names))


def _idea_rows(s: Session, text: str, story_ids: list[int], scope_ids: list[int], time: Stamp) -> list[IdeaHistory]:
    rows = s.scalars(
        select(IdeaHistory)
        .join(Idea, Idea.id == IdeaHistory.idea_id)
        .where(dated_alive_at(IdeaHistory, time),
               or_(IdeaHistory.location_id.is_(None), IdeaHistory.location_id.in_(scope_ids)),
               or_(Idea.story_id.is_(None), Idea.story_id.in_(story_ids)))
        .options(joinedload(IdeaHistory.idea), joinedload(IdeaHistory.location))
        .order_by(IdeaHistory.idea_id, IdeaHistory.id)
        .execution_options(populate_existing=True)).all()
    return [row for row in rows if _mentioned(text, [row.idea.name, row.name])]


def _place_rows(s: Session, text: str, story_ids: list[int], location_id: int | None, time: Stamp) -> list[LocationHistory]:
    named = [location.id for location in s.scalars(
        select(Location).where(Location.name.is_not(None),
                               or_(Location.story_id.is_(None), Location.story_id.in_(story_ids)))).all()
             if _mentioned(text, [location.name])]
    return list(s.scalars(
        select(LocationHistory)
        .where(LocationHistory.location_id.in_([*([] if location_id is None else [location_id]), *named]),
               LocationHistory.start.is_not(None), LocationHistory.start <= time)
        .options(joinedload(LocationHistory.location))
        .order_by(LocationHistory.location_id, LocationHistory.start, LocationHistory.id)
        .execution_options(populate_existing=True)).all())


def _knowable_idea(row: IdeaHistory) -> KnowableRow:
    essence = row.idea.text or ""
    if len(essence) > constants.IDEA_CONTEXT_LETTERS:
        essence = essence[:constants.IDEA_CONTEXT_LETTERS] + "…"
    return KnowableRow(table="idea_history", id=row.id, name=row.name, essence_name=row.idea.name, essence=essence,
                       detail=row.detail, place=None if row.location is None else row.location.name,
                       start=row.start, end=row.end)


def _knowable_place(row: LocationHistory) -> KnowableRow:
    return KnowableRow(table="location_history", id=row.id, name=row.location.name or f"場所 id={row.location_id}",
                       detail=row.description, place=row.location.name, start=row.start)


def _residences(s: Session, character_id: int, time: Stamp) -> list[Residence]:
    rows = s.scalars(
        select(CharacterLocation)
        .where(CharacterLocation.character_id == character_id,
               or_(CharacterLocation.start.is_(None), CharacterLocation.start <= time))
        .options(joinedload(CharacterLocation.location))
        .order_by(CharacterLocation.start.asc().nulls_first(), CharacterLocation.id)
        .execution_options(populate_existing=True)).all()
    return [Residence(place=row.location.name or f"場所 id={row.location_id}", start=row.start,
                      end=row.end if row.end is not None and row.end <= time else None)
            for row in rows]


def _plot(s: Session, plot_id: int) -> Plot:
    plot = s.scalar(
        select(Plot).where(Plot.id == plot_id)
        .options(joinedload(Plot.location), selectinload(Plot.plot_characters).joinedload(PlotCharacter.character))
        .execution_options(populate_existing=True))
    if plot is None:
        raise ValueError(f"プロット id={plot_id} が見つからない")
    return plot


def _clipped(text: str) -> str:
    if len(text) > constants.KNOWLEDGE_HAPPENED_LETTERS:
        return text[:constants.KNOWLEDGE_HAPPENED_LETTERS] + "…"
    return text


def knowledge_targets(s: Session, episode_id: int | None = None, plot_id: int | None = None) -> KnowledgeTargets:
    """話(本文も読む)かプロットに出てきた行と登場人物。時刻はプロットの終わり(空なら始まり)。"""
    if episode_id is not None:
        episode = load_episode(s, episode_id)
        plot, body = episode.plot, episode.main_text or ""
    elif plot_id is not None:
        plot, body = _plot(s, plot_id), ""
    else:
        raise ValueError("話かプロットを指す")
    time = plot.end or plot.start
    if time is None:
        raise ValueError(f"プロット id={plot.id} の時刻(start)が空")
    happened = "\n\n".join(text for text in [plot.text or "", body] if text)
    text = normalized(happened)
    location = plot.location
    scope_ids = [] if location is None else common_query.idea_scope_ids(s, location.id)
    story_ids = [] if plot.story_id is None else common_query.story_path_ids(s, plot.story_id)
    # 場所を読み直すと来歴から場所への結び付きが外れるので、住まい(場所を読む)は来歴の行より先に読む
    members = [CastMember(character_id=character.id, name=character.name, age=age_at(character, time),
                          text=character.text, residences=_residences(s, character.id, time))
               for character in cast.cast_characters(plot)]
    cast_ids = {member.character_id for member in members}
    found = [(_knowable_idea(row), row.knowers) for row in _idea_rows(s, text, story_ids, scope_ids, time)]
    found += [(_knowable_place(row), row.knowers)
              for row in _place_rows(s, text, story_ids, None if location is None else location.id, time)]
    rows = []
    for row, knowers in found:
        row.knower_ids = sorted({knower.knower_id for knower in knowers} & cast_ids)
        if len(row.knower_ids) < len(cast_ids):
            rows.append(row)
    return KnowledgeTargets(time=time, place=None if location is None else location.name,
                            happened=_clipped(happened), cast=members, rows=rows)


_KNOWER_MODELS = {"idea_history": (IdeaHistory, IdeaHistoryKnower, "idea_history_id"),
                  "location_history": (LocationHistory, LocationHistoryKnower, "location_history_id")}


def save_knowers(s: Session, time: Stamp, knowers: list[NewKnower]) -> int:
    """知った人物を知る相手に足す。知った時刻が読めなければ足さない。知った時刻は、行の始まりより前なら行の始まりに、
    話・プロットの終わりより後なら終わりにする。もう同じ人物が入っている行(画面で足したなど)には足さない。"""
    added = 0
    for knower in knowers:
        start = Stamp.parse(knower.start)
        if start is None:
            logger.warning(f"{knower.table} id={knower.row_id} の人物 id={knower.knower_id} の知った時刻が読めない: {knower.start!r}")
            continue
        history_model, model, column = _KNOWER_MODELS[knower.table]
        if s.scalar(select(model.id).where(getattr(model, column) == knower.row_id,
                                           model.knower_id == knower.knower_id)) is not None:
            continue
        begins = s.get_one(history_model, knower.row_id).start
        if begins is not None and start < begins:
            start = begins
        s.add(model(**{column: knower.row_id}, knower_id=knower.knower_id, start=min(start, time)))
        added += 1
    s.flush()
    return added
