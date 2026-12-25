#!/usr/bin/env python3
"""行の一覧・一件・追加・修正。読むのは select で直接、書くのは入口の `execute(s)` 越し。

行は表ごとの `record_model`(入口のレスポンスと同じモデル)に詰め、API の型(`gui/api/models.py`)に渡すときに dump する。
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, Field, SerializeAsAny, model_serializer
from sqlalchemy import ColumnElement, func, inspect as sa_inspect, or_, select
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import InstrumentedAttribute, Session

from data_access_logic.entrypoint import UnknownFieldError, loading, record_of
from data_access_logic.episode.reading import EpisodeNeighbors, neighbor_episodes
from data_access_logic.episode.record import EpisodeRecord
from data_access_logic.event.record import EventRecord
from data_access_logic.label import clipped, label_of
from data_access_logic.location.record import LocationRecord
from data_access_logic.map.collect import detail_children_of
from data_access_logic.material import Material
from data_access_logic.plot.chain import plot_chain_depths
from data_access_logic.plot.neighbors import PlotNeighbors, neighbor_plots
from data_access_logic.plot.record import PlotRecord
from data_access_logic.query import common_query
from data_access_logic.story import scope
from data_access_logic.story.record import StoryRecord
from db import story_scope
from db.child_lists import child_model
from db.schema import Base, Character, Episode, Event, Plot
from db.stamp import using_calendar
from gui.api.chapter_filter import chapter_condition, filters_by_chapter
from gui.api.models import Labels, Option, RecordList, RecordResponse
from gui.api.tables import TABLE_BY_NAME, TableSpec, spec_of, writer_of

# エピソード画面の「関連」に出す出来事・話の件数の上限(時期だけで絞ると際限なく広がりうるため)
_CONTEXT_LIMIT = 100


class RecordSummary(BaseModel):
    """一覧の一行。行の欄から本文の列を外し、呼び名と本文の頭を同じ段に並べる。"""

    record: SerializeAsAny[Material]
    text_columns: tuple[str, ...] = Field(exclude=True)
    label: str
    preview: str

    @model_serializer(mode="wrap")
    def _flat(self, handler: Any) -> dict[str, Any]:
        data = handler(self)
        columns = data.pop("record")
        return {**{key: value for key, value in columns.items() if key not in self.text_columns}, **data}


class EpisodeLink(BaseModel):
    table: str
    id: int
    label: str
    letters: int
    # 作品の暦で数えた始まりと、同じ時刻を西暦で数えたもの(作品の画面が並べて出す)。暦の無い作品では同じ
    start: str | None = None
    western_start: str | None = None


class ContextBlock(BaseModel):
    items: list[RecordSummary]
    labels: Labels


class EpisodeContext(BaseModel):
    event: ContextBlock


class Related(BaseModel):
    """フォームに載せない、表示だけの関連情報。表ごとに持つ欄が違い、無い欄は画面に出さない。"""


class StoryRelated(Related):
    episodes: list[EpisodeLink]


class EpisodeRelated(Related):
    # 時期の無い話は、重なる出来事・作品を出しようがないので None
    context: EpisodeContext | None
    # 話の画面が、行を読んでから別に引き直さずに済むよう一緒に返す(Lambda への往復を一回にする)
    neighbors: EpisodeNeighbors
    # 本文のプレビューに出す、ルビ付きの文。まだ作っていなければ空
    ruby_text: str


class PlotRelated(Related):
    # 前後のプロット(同じ作品の時刻の順)。プロットの画面が、行と一緒に受けて前後へ移るボタンに使う
    neighbors: PlotNeighbors
    # 親をたどった一番上までのプロット(`PlotRecord` と、このプロットから何段上かの `depth`。親が 1)。
    # 近い順で、時刻はプロットごとにその暦で書く
    upper_plots: list[dict[str, Any]]


class LocationRelated(Related):
    # 詳細の子の数。1 以上なら、この場所の詳細マップへ飛べる
    detail_children: int
    # 詳細の場所なら、この場所を出す詳細マップの場所(親)。全体の地図には出ないので、地図へはそこから飛ぶ
    detail_map_id: int | None


def _preview(spec: TableSpec, row: Base) -> str:
    # 話は、話のプロットの文を本文より先に見る
    for name in (*(("plot_text",) if spec.name == "episode" else ()), *spec.model.TEXT_COLUMNS):
        value = (getattr(row, name) or "").strip()
        if value:
            return clipped(value)
    return ""


def _summary(spec: TableSpec, row: Base) -> RecordSummary:
    # 話のプロットの文(`plot_text`)は話の列ではないが、一覧には載せない長い文
    return RecordSummary(record=spec.record_model.model_validate(row),
                         text_columns=(*spec.model.TEXT_COLUMNS, "text", "plot_text"),
                         label=label_of(spec.model, row), preview=_preview(spec, row))


def summaries_of(s: Session, spec: TableSpec, rows: Sequence[Base]) -> tuple[list[RecordSummary], Labels]:
    """`rows` は `loading` で読んだ行。一覧の行と、その参照先の名前。"""
    summaries = [_summary(spec, row) for row in rows]
    return summaries, reference_labels(s, spec, [summary.record for summary in summaries])


def reference_labels(s: Session, spec: TableSpec, records: list[Material]) -> Labels:
    """参照先(`*_id` の列と、出来事の当事者・話の登場人物)の名前を、参照先のテーブルごとに一回の select で引く。"""
    wanted: dict[str, dict[str, set[int]]] = {}
    for column in spec.model.__table__.columns:
        for foreign_key in column.foreign_keys:
            ids = {getattr(record, column.key) for record in records} - {None}
            wanted.setdefault(foreign_key.column.table.name, {})[column.key] = ids
    if spec.model is Episode:
        # 作品・暦・場所は話のプロットの列
        episodes = [record for record in records if isinstance(record, EpisodeRecord)]
        wanted.setdefault("story", {})["story_id"] = {record.story_id for record in episodes}
        wanted.setdefault("custom_stamp", {})["custom_stamp_id"] = {record.custom_stamp_id for record in episodes} - {None}
        wanted.setdefault("location", {})["location_id"] = {record.location_id for record in episodes} - {None}
    if spec.model in (Event, Episode):
        wanted.setdefault("character", {})["character_ids"] = {
            id_ for record in records if isinstance(record, (EventRecord, EpisodeRecord)) for id_ in record.character_ids}
    labels: Labels = {}
    for table, columns in wanted.items():
        target = TABLE_BY_NAME.get(table)
        ids = set().union(*columns.values())
        if target is None or not ids:
            continue
        rows = s.scalars(select(target.model).where(target.model.id.in_(ids))).all()
        names = {row.id: label_of(target.model, row) for row in rows}
        for key, column_ids in columns.items():
            labels[key] = {id_: names[id_] for id_ in column_ids if id_ in names}
    return labels


def _filter_value(column: ColumnElement[Any], value: str) -> Any:
    if value == "null":
        return None
    python_type = getattr(column.type, "python_type", str)
    if python_type is bool:
        return value.lower() in ("1", "true", "yes", "on")
    if python_type in (int, float):
        return python_type(value)
    return value


def _ordering(model: type[Base], sort: str, order: str) -> list[ColumnElement[Any] | InstrumentedAttribute[Any]]:
    column = model.__table__.columns.get(sort)
    # 話の題・時刻は話のプロットの列を写した属性(`Episode.start` など)で、列ではないが並べられる
    if column is None and not isinstance(sa_inspect(model).all_orm_descriptors.get(sort), hybrid_property):
        raise UnknownFieldError(f"{model.__tablename__} に列 {sort} は無い")
    key = getattr(model, sort)
    desc = order == "desc"
    # 空の行はどちら向きでも後ろに、同じ値の中は id 順に
    return [key.is_(None), key.desc() if desc else key, model.id.desc() if desc else model.id]


def _search_condition(spec: TableSpec, q: str) -> ColumnElement[bool]:
    """`histories.description` のように点で区切った名前は、子の行のどれかの列に当たるかで見る。"""
    conditions = []
    for name in spec.search_columns:
        relation, _, column = name.rpartition(".")
        if relation:
            child = child_model(spec.model, relation)
            matched = getattr(child, column).contains(q, autoescape=True)
            related = getattr(spec.model, relation)
            conditions.append(related.any(matched) if sa_inspect(spec.model).relationships[relation].uselist
                              else related.has(matched))
        else:
            conditions.append(getattr(spec.model, name).contains(q, autoescape=True))
    return or_(*conditions)


def list_records(s: Session, spec: TableSpec, q: str | None, limit: int, offset: int,
                 sort: str, order: str, filters: dict[str, str], chapter: int | None = None) -> RecordList:
    """`chapter` は章(作品の id)。章で絞れない表(`chapter_filter.py`)では効かない"""
    model = spec.model
    conditions = []
    if chapter is not None and filters_by_chapter(model):
        conditions.append(chapter_condition(s, model, chapter))
    if q:
        conditions.append(_search_condition(spec, q))
    for key, value in filters.items():
        column = model.__table__.columns.get(key)
        # 話の作品・暦は話のプロットの列を写した属性(`Episode.story_id` など)で、列ではないが絞れる
        if column is None and isinstance(sa_inspect(model).all_orm_descriptors.get(key), hybrid_property):
            column = getattr(model, key)
        if column is None or value == "":
            continue
        parsed = _filter_value(column, value)
        conditions.append(getattr(model, key).is_(None) if parsed is None else getattr(model, key) == parsed)
    total = s.scalar(select(func.count()).select_from(model).where(*conditions)) or 0
    rows = s.scalars(loading(select(model).where(*conditions).order_by(*_ordering(model, sort, order))
                             .limit(limit).offset(offset), spec.record_model)).all()
    summaries, labels = summaries_of(s, spec, rows)
    # session は行を弱い参照でしか持たないので、書き出すまで手元に置く
    _owners = _calendar_owners(s, model, rows)
    return RecordList(total=total, limit=limit, offset=offset,
                      items=[_dumped_in_own_calendar(s, spec, row, summary) for row, summary in zip(rows, summaries)],
                      labels=labels)


def _calendar_owners(s: Session, model: type[Base], rows: Sequence[Base]) -> list[Base]:
    """暦を持たない子の行の、持ち主の行。`custom_stamp_of_row` が一行ずつ引かないよう、先にまとめて読む"""
    if "custom_stamp_id" in model.__table__.columns:
        return []
    owners: list[Base] = []
    for column in model.__table__.columns:
        for foreign_key in column.foreign_keys:
            target = TABLE_BY_NAME.get(foreign_key.column.table.name)
            ids = {getattr(row, column.key) for row in rows} - {None}
            if target is not None and ids:
                owners.extend(s.scalars(select(target.model).where(target.model.id.in_(ids))).all())
    return owners


def _dumped_in_own_calendar(s: Session, spec: TableSpec, row: Base, summary: RecordSummary) -> dict[str, Any]:
    """一覧の行は、行ごとにその行の暦で時刻を書く(暦の違う行が並んでも、行の画面と同じ表記にする)。"""
    with using_calendar(scope.calendar_of(s, scope.custom_stamp_of_row(s, spec.model, row.id))):
        return summary.model_dump(mode="json")


def options(s: Session, spec: TableSpec, q: str | None, limit: int, ids: list[int] | None = None) -> list[Option]:
    model = spec.model
    conditions = []
    if q:
        conditions.append(_search_condition(spec, q))
    if ids:
        conditions.append(model.id.in_(ids))
    # 人物はメインキャラクターを先に並べる(プロットの登場人物で選ぶことが多い)
    ordering = (Character.main_character.desc(), model.id) if model is Character else (model.id,)
    rows = s.scalars(select(model).where(*conditions).order_by(*ordering).limit(limit)).all()
    parent_column = spec.tree_parent_column
    return [Option(id=row.id, label=label_of(model, row),
                   parent_id=getattr(row, parent_column) if parent_column else None,
                   born=_born_in_own_calendar(s, row) if isinstance(row, Character) else None)
            for row in rows]


def _born_in_own_calendar(s: Session, character: Character) -> str | None:
    """人物の生まれは、人物の暦で書く(画面は、話の時刻と同じ暦の桁どうしで歳を数える。選んでいる作品の暦に依らない)。"""
    if character.start is None:
        return None
    with using_calendar(scope.calendar_of(s, character.custom_stamp_id)):
        return str(character.start)


def _context_block(s: Session, table: str, rows: Sequence[Base]) -> ContextBlock:
    items, labels = summaries_of(s, spec_of(table), rows)
    return ContextBlock(items=items, labels=labels)


def _episode_context(s: Session, episode: EpisodeRecord) -> EpisodeContext:
    """話の時期(start〜end)・場所(location_id)に重なる出来事。

    人物・場所はここでは拾わない(話の人物と場所は、話のプロットが持つ)。
    """
    since = episode.start
    until = episode.end or since
    location_ids = set(common_query.descendant_location_ids(s, episode.location_id)) if episode.location_id else set()

    event_conditions = [Event.time.between(since, until)]
    if location_ids:
        event_conditions.append(Event.location_id.in_(location_ids))
    events = s.scalars(loading(select(Event).where(*event_conditions)
                               .order_by(Event.time, Event.id).limit(_CONTEXT_LIMIT), EventRecord)).all()

    return EpisodeContext(event=_context_block(s, "event", events))


def _plot_in_own_calendar(s: Session, plot: Plot) -> dict[str, Any]:
    """先祖のプロットは暦が違うこともあるので、プロットごとにその暦で時刻を書く。"""
    with using_calendar(scope.calendar_of(s, plot.custom_stamp_id)):
        return PlotRecord.model_validate(plot).model_dump(mode="json")


def related_of(s: Session, record: Material) -> Related:
    if isinstance(record, StoryRecord):
        episodes = s.scalars(common_query.story_episodes_select(record.id)).all()
        return StoryRelated(episodes=[
            EpisodeLink(table=Episode.__tablename__, id=episode.id, label=label_of(Episode, episode),
                        letters=episode.letters, start=None if episode.start is None else str(episode.start),
                        western_start=None if episode.start is None else episode.start.western_text())
            for episode in episodes])
    if isinstance(record, EpisodeRecord):
        return EpisodeRelated(
            context=_episode_context(s, record) if record.start is not None else None,
            neighbors=neighbor_episodes(s, record.id),
            ruby_text=common_query.get_row(s, Episode, record.id).ruby_text)
    if isinstance(record, PlotRecord):
        return PlotRelated(
            neighbors=neighbor_plots(s, record.id),
            upper_plots=[{**_plot_in_own_calendar(s, plot), "depth": depth} for plot, depth in plot_chain_depths(
                s, record.id, *PlotRecord.LOAD_OPTIONS, with_self=False)])
    if isinstance(record, LocationRecord):
        return LocationRelated(detail_children=detail_children_of(s, [record.id]).get(record.id, 0),
                               detail_map_id=record.parent_id if record.map_detail else None)
    return Related()


def response_of(s: Session, spec: TableSpec, record: Material) -> RecordResponse:
    return RecordResponse(record=record.model_dump(mode="json"), label=label_of(spec.model, record),
                          labels=reference_labels(s, spec, [record]),
                          related=related_of(s, record).model_dump(mode="json"))


def get_record(s: Session, spec: TableSpec, record_id: int) -> RecordResponse:
    row = common_query.get_row(s, spec.model, record_id)
    return response_of(s, spec, record_of(s, spec.record_model, row))


def create_record(s: Session, spec: TableSpec, data: dict[str, Any]) -> Material:
    writer = writer_of(spec.name)
    # 手元のスキルは HTTP の口を通さず直に呼ぶので、ここでも作品の暦を立てる(立てないと時刻を西暦で読み、暦も西暦で足す)。
    # 欄から作品が決まらなければ、呼んだ側が立てた文脈(HTTP の口の作品の見出し)のまま
    with story_scope.scoped(scope.args_scope_in(s, data)):
        return _written(s, writer.creator(writer.create_form.model_validate(data)))


def update_record(s: Session, spec: TableSpec, record_id: int, data: dict[str, Any]) -> Material:
    writer = writer_of(spec.name)
    return _written(s, writer.updater(writer.update_form(id=record_id, **data)))


def _written(s: Session, entrance: Any) -> Material:
    record = entrance.execute(s)
    entrance.verify(s)
    return record
