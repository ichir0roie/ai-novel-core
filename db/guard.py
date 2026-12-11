#!/usr/bin/env python3
"""書き手(`db/writer.py`)ごとの守り。展開の中で足した出来事には、その展開を結ぶ。

行の書き込みのたびに SQLAlchemy の mapper の事象(足す・直す・消す)で走るので、入口ごとに守りを書かなくても、
来歴の配列をまるごと置き換える入口や、親を消して子が連れて消える場合まで同じに守る。
`delete(...)` / `update(...)` の一括の書き込みは mapper の事象を通らないので、`do_orm_execute` で当たる行を引いて守る。

- 作者(`user`): どの行も直せる。足した行の出自は `user`(AI の生成の流れの中なら `ai`)。AI の行を直すと、その行は作者の行になる
- 作者モード(`ai`): 出自 `ai` の行だけを直せる・消せる。作品・話・書き方など、AI に書かせない表には触れない
- 人物モード(`ai_append`): 足すことと、`end` で終わりを付けることだけ(同じトランザクションで足した行を整えるのは、足すことに数える)
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import event, select
from sqlalchemy.orm import ORMExecuteState, Session, object_session
from sqlalchemy.orm.base import NO_VALUE
from sqlalchemy import inspect as sa_inspect

from db.schema import TIMESTAMP_COLUMNS, Base, Event, Origin, OriginMixin
from db.stamp import Stamp
from db.writer import Writer, current

# AI の書き手が足す・直す・消すことのできない表。話・作品は作者だけが作る(筋はプロットで持つ)
AI_FORBIDDEN_TABLES = frozenset({
    "story", "episode", "episode_text_history", "oracle", "style_preference", "narou_part",
    "personality_level",
})
# 人物モードが足す・直すこともできない表。プロットは作者と作者モードの AI が組み、人物は出来事で動く
# 群れの形(群れ・上下・ルール・線・来歴・外からの見方)も作者側の構造なので、人物モードは書けない。所属・役・結び・知る相手は足せる
AI_APPEND_FORBIDDEN_TABLES = frozenset({
    "plot", "plot_link", "plot_character", "plot_social_group", "social_group", "social_group_parent", "social_group_norm", "social_group_tie",
    "social_group_tie_knower", "social_group_history", "social_group_history_knower", "social_group_view",
})
# 守らない表(本文から作り直す派生と、展開そのもの)。プロットの文の履歴は、作者モードの AI が自分のプロットを直したときにも
# `db/text_history.py` が足す派生なので、ここに入れる(書けるかはプロットの行の守りで決まる)
UNGUARDED_TABLES = frozenset({"event_summary", "episode_summary", "expansion", "plot_text_history"})
# 人物モードが直してよい列。終わりを付ける(空なら時刻を入れ、入っていればそれより前に早める)ことだけを許す
APPENDABLE_COLUMN = "end"
# 人物モードが、自分たち(AI)の書いた行だけを直してよい列。毎日の記録を行として積まずに整理するため、続いている出来事を延ばして
# 本文を整え(`expansion/acting.py` の `save_day`)、最近 AI が書いた思いの強さを直す(`character/motivations.py`)
AI_APPEND_EDITABLE = {"event": frozenset({"end", "text"}), "character_motivation": frozenset({"strength"})}
# このトランザクションで足した行を、セッションの info に持つ鍵
_INSERTED_KEY = "guard_inserted"


class ProtectedRowError(PermissionError):
    pass


def _label(target: Base) -> str:
    return f"{target.__tablename__} id={target.id}"


def _stored_origin(connection, target: Base) -> Any:
    """書き換える前の db の行の出自。"""
    table = target.__table__
    return connection.execute(select(table.c.origin).where(table.c.id == target.id)).scalar_one()


def _changes(target: Base) -> dict[str, tuple[Any, Any]]:
    """この flush で値の変わった列(同じ値を入れ直しただけの列は入れない)。"""
    state = sa_inspect(target)
    changed = {}
    for column in target.__table__.columns:
        key = column.key
        if key in TIMESTAMP_COLUMNS or key not in state.committed_state:
            continue
        old, new = state.committed_state[key], state.dict.get(key)
        if old is NO_VALUE or old != new:
            changed[key] = (old, new)
    return changed


def _check_ai_table(target: Base, action: str) -> None:
    """`action` は「足せない」「直せない」「消せない」。"""
    table = target.__tablename__
    if table in AI_FORBIDDEN_TABLES or not isinstance(target, OriginMixin):
        raise ProtectedRowError(f"AI の書き手は {table} の行を{action}")
    if current().writer is Writer.AI_APPEND and table in AI_APPEND_FORBIDDEN_TABLES:
        raise ProtectedRowError(f"人物モードは {table} の行を{action}")


def _before_insert(_mapper, _connection, target: Base) -> None:
    if target.__tablename__ in UNGUARDED_TABLES:
        return
    state = current()
    if state.by_ai:
        _check_ai_table(target, "足せない")
    if isinstance(target, OriginMixin) and not state.rewriting:
        target.origin = (Origin.AI if state.by_ai or state.generated else Origin.USER).value
    if isinstance(target, Event) and state.expansion_id is not None:
        target.expansion_id = state.expansion_id


def _inserted(target: Base) -> set[tuple[str, int]]:
    """このトランザクションで足した行。足した直後にその行を整える(親を結ぶ・終わりを入れる)のは、足すことのうちに数える。"""
    session = object_session(target)
    return set() if session is None else session.info.setdefault(_INSERTED_KEY, set())


def _forget_inserted(session: Session, *_args) -> None:
    session.info.pop(_INSERTED_KEY, None)


def _after_insert(_mapper, _connection, target: Base) -> None:
    _inserted(target).add((target.__tablename__, target.id))


def _check_append(target: Base, changes: dict[str, tuple[Any, Any]]) -> None:
    editable = AI_APPEND_EDITABLE.get(target.__tablename__, frozenset())
    if editable and getattr(target, "origin", None) == Origin.AI and set(changes) <= editable:
        return
    if set(changes) != {APPENDABLE_COLUMN}:
        raise ProtectedRowError(
            f"人物モードは {_label(target)} の {', '.join(sorted(changes))} を直せない(end で終わりを付けることだけ)")
    old, new = (Stamp.parse(value) for value in changes[APPENDABLE_COLUMN])
    # 没年まで続く居場所の行のように、先に入っている end より前で終えるのは、終わりを付けることに数える
    if new is None or (old is not None and not new < old):
        raise ProtectedRowError(f"人物モードは {_label(target)} の end を空に戻したり先へ延ばしたりできない")
    start = getattr(target, "start", None)
    if isinstance(start, Stamp) and new < start:
        raise ProtectedRowError(f"{_label(target)} の end を start より前にはできない")


def _before_update(_mapper, connection, target: Base) -> None:
    if target.__tablename__ in UNGUARDED_TABLES:
        return
    changes = _changes(target)
    state = current()
    if isinstance(target, OriginMixin) and "origin" in changes and not state.rewriting:
        # 出自は守りだけが決める(入口・画面から渡された値は使わない)
        old = changes.pop("origin")[0]
        target.origin = _stored_origin(connection, target) if old is NO_VALUE else old
    if not changes or state.rewriting:
        return
    if state.writer is Writer.AI_APPEND:
        _check_ai_table(target, "直せない")
        if (target.__tablename__, target.id) not in _inserted(target):
            _check_append(target, changes)
    elif state.by_ai:
        _check_ai_table(target, "直せない")
        if getattr(target, "origin", None) == Origin.USER:
            raise ProtectedRowError(f"AI の書き手は作者の行 {_label(target)} を直せない")
    elif isinstance(target, OriginMixin) and target.origin == Origin.AI and not state.generated:
        target.origin = Origin.USER.value


def _check_ai_delete(target: Base) -> None:
    state = current()
    if not state.by_ai or target.__tablename__ in UNGUARDED_TABLES:
        return
    _check_ai_table(target, "消せない")
    if state.writer is Writer.AI_APPEND:
        raise ProtectedRowError(f"人物モードは {_label(target)} を消せない")
    if getattr(target, "origin", None) == Origin.USER:
        raise ProtectedRowError(f"AI の書き手は作者の行 {_label(target)} を消せない")


def _before_delete(_mapper, _connection, target: Base) -> None:
    _check_ai_delete(target)


def _bulk(execute_state: ORMExecuteState) -> None:
    """AI の書き手の `delete(...)` / `update(...)` の一括の書き込みを、当たる行ごとに守る。"""
    if not (execute_state.is_delete or execute_state.is_update):
        return
    state = current()
    mapper = execute_state.bind_mapper
    if mapper is None or not state.by_ai:
        return
    model = mapper.class_
    if model.__tablename__ in UNGUARDED_TABLES:
        return
    if execute_state.is_update:
        raise ProtectedRowError(f"AI の書き手は {model.__tablename__} の行を一括では直せない")
    statement = execute_state.statement
    session = execute_state.session
    rows = session.scalars(select(model).where(statement.whereclause)).all()  # type: ignore[attr-defined]
    for row in rows:
        _check_ai_delete(row)


def install() -> None:
    event.listen(Base, "before_insert", _before_insert, propagate=True)
    event.listen(Base, "after_insert", _after_insert, propagate=True)
    event.listen(Base, "before_update", _before_update, propagate=True)
    event.listen(Base, "before_delete", _before_delete, propagate=True)
    event.listen(Session, "do_orm_execute", _bulk)
    event.listen(Session, "after_commit", _forget_inserted)
    event.listen(Session, "after_soft_rollback", _forget_inserted)
