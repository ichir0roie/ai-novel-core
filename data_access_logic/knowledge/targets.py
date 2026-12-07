"""話の登場人物ごとに、まだ知っているかを決めていないアイデアの呼び名・場所の来歴を挙げ、決めた知る相手を書く。

決める行は、人物役に渡すのと同じく話に関わるものだけにする(全部の人物に全部の行を決めると行が増えすぎる)。
- アイデアの呼び名: プロットに本質の名前か呼び名が出るアイデアの、話の時刻に効き、話の場所で効く行
- 場所の来歴: 話の場所と、その上の場所と、プロットに名前の出る場所の、話の時刻までに起きた行

人物がその行の知る相手に一度でも入っていれば(知った時刻が話より後でも)、決めたものとして挙げない。
知らないと決めた行は書かないので、次の話でまた決める(時が経てば知ることもある)。
"""
from __future__ import annotations

import logging

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from data_access_logic import constants
from data_access_logic.character.cast import age_at
from data_access_logic.character.knowledge import Viewer, known_histories
from data_access_logic.episode.material import load_episode
from data_access_logic.episode.mentions import cast_characters
from data_access_logic.history_start import start_for_prompt
from data_access_logic.idea.models import normalized
from data_access_logic.knowledge.models import (
    Judged, KnowableRow, KnowledgeTargets, NewKnower, Residence,
)
from data_access_logic.query import common_query
from data_access_logic.query.period import dated_alive_at
from db.schema import (
    Character, CharacterLocation, Idea, IdeaHistory, IdeaHistoryKnower, Location, LocationHistory,
    LocationHistoryKnower,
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


def _place_rows(s: Session, text: str, story_ids: list[int], scope_ids: list[int], time: Stamp) -> list[LocationHistory]:
    named = [location.id for location in s.scalars(
        select(Location).where(Location.name.is_not(None),
                               or_(Location.story_id.is_(None), Location.story_id.in_(story_ids)))).all()
             if _mentioned(text, [location.name])]
    return list(s.scalars(
        select(LocationHistory)
        .where(LocationHistory.location_id.in_([*scope_ids, *named]),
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


def _residences(s: Session, character: Character, time: Stamp) -> list[Residence]:
    rows = s.scalars(
        select(CharacterLocation)
        .where(CharacterLocation.character_id == character.id,
               or_(CharacterLocation.start.is_(None), CharacterLocation.start <= time))
        .options(joinedload(CharacterLocation.location))
        .order_by(CharacterLocation.start.asc().nulls_first(), CharacterLocation.id)
        .execution_options(populate_existing=True)).all()
    residences = []
    for row in rows:
        left = row.end if row.end is not None and row.end <= time else None
        born = character.start
        residences.append(Residence(
            place=row.location.name or f"場所 id={row.location_id}", start=row.start, end=left,
            age_from=None if born is None else age_at(character, row.start or born),
            age_to=None if born is None else age_at(character, left or time)))
    return residences


def _recent_histories(character: Character, time: Stamp) -> list[str]:
    known = known_histories(character.histories, Viewer(character_id=character.id, time=time))
    return [f"{start_for_prompt(row.start) or '時期不明'} {row.description}"
            for row in known[-constants.KNOWLEDGE_JUDGE_HISTORY_LIMIT:]]


def knowledge_targets(s: Session, episode_id: int) -> KnowledgeTargets:
    episode = load_episode(s, episode_id)
    time = episode.start
    if time is None:
        raise ValueError(f"話 id={episode_id} の時刻(start)が空")
    text = normalized(episode.plot_text)
    location = episode.plot.location
    scope_ids = [] if location is None else common_query.idea_scope_ids(s, location.id)
    story_ids = [] if episode.plot.story_id is None else common_query.story_path_ids(s, episode.plot.story_id)
    # 人物を読み直すと場所の行も読み直され、来歴から場所への結び付きが外れるので、先にマテリアルへ写す
    knowable = [(_knowable_idea(row), {knower.knower_id for knower in row.knowers})
                for row in _idea_rows(s, text, story_ids, scope_ids, time)]
    knowable += [(_knowable_place(row), {knower.knower_id for knower in row.knowers})
                 for row in _place_rows(s, text, story_ids, scope_ids, time)]
    judged = []
    for character in cast_characters(episode):
        rows = [row for row, knower_ids in knowable if character.id not in knower_ids]
        if not rows:
            continue
        judged.append(Judged(
            character_id=character.id, name=character.name, age=age_at(character, time), text=character.text,
            residences=_residences(s, character, time), histories=_recent_histories(character, time), rows=rows))
    return KnowledgeTargets(time=time, place=None if location is None else location.name, judged=judged)


_KNOWER_MODELS = {"idea_history": (IdeaHistory, IdeaHistoryKnower, "idea_history_id"),
                  "location_history": (LocationHistory, LocationHistoryKnower, "location_history_id")}


def save_knowers(s: Session, time: Stamp, knowers: list[NewKnower]) -> int:
    """決めた知る相手を足す。知った時刻が読めなければ足さない。知った時刻は、行の始まりより前なら行の始まりに、
    話の時刻より後なら話の時刻にする。そのあいだに同じ人物が入った行(画面で足したなど)には足さない。"""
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
