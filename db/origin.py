#!/usr/bin/env python3
"""行の出自(`origin`)を書き手(`db/writer.py`)から入れる。展開の中で足した出来事には、その展開を結ぶ。

出自は誰が書いたかの記録で、書き込みを止めることには使わない。どの書き手も、どの表のどの行も足す・直す・消すことができる。
行の書き込みのたびに SQLAlchemy の mapper の事象(足す・直す)で走るので、入口ごとに出自を書かなくてよい。

- 足した行の出自は、作者の書き手なら `user`、AI の書き手(作者モード・人物モード)か AI の生成の流れの中なら `ai`
- 入口・画面から渡された出自の値は使わない
- 作者の書き手が AI の行を直すと、その行は作者の行になる(AI の生成の流れの中で直したときは変えない)
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import event, select
from sqlalchemy.orm.base import NO_VALUE
from sqlalchemy import inspect as sa_inspect

from db.schema import TIMESTAMP_COLUMNS, Base, Event, Origin, OriginMixin
from db.writer import current

# 出自を入れない表(本文から作り直す派生と、展開そのもの)
UNSTAMPED_TABLES = frozenset({"event_summary", "episode_summary", "expansion", "plot_text_history"})


def _stored_origin(connection, target: Base) -> Any:
    """書き換える前の db の行の出自。"""
    table = target.__table__
    return connection.execute(select(table.c.origin).where(table.c.id == target.id)).scalar_one()


def _changed_columns(target: Base) -> dict[str, Any]:
    """この flush で値の変わった列と、変わる前の値(同じ値を入れ直しただけの列は入れない)。"""
    state = sa_inspect(target)
    changed = {}
    for column in target.__table__.columns:
        key = column.key
        if key in TIMESTAMP_COLUMNS or key not in state.committed_state:
            continue
        old, new = state.committed_state[key], state.dict.get(key)
        if old is NO_VALUE or old != new:
            changed[key] = old
    return changed


def _before_insert(_mapper, _connection, target: Base) -> None:
    if target.__tablename__ in UNSTAMPED_TABLES:
        return
    state = current()
    if isinstance(target, OriginMixin) and not state.rewriting:
        target.origin = (Origin.AI if state.by_ai or state.generated else Origin.USER).value
    if isinstance(target, Event) and state.expansion_id is not None:
        target.expansion_id = state.expansion_id


def _before_update(_mapper, connection, target: Base) -> None:
    if target.__tablename__ in UNSTAMPED_TABLES or not isinstance(target, OriginMixin):
        return
    state = current()
    if state.rewriting:
        return
    changes = _changed_columns(target)
    if "origin" in changes:
        old = changes.pop("origin")
        target.origin = _stored_origin(connection, target) if old is NO_VALUE else old
    if changes and not state.by_ai and not state.generated and target.origin == Origin.AI:
        target.origin = Origin.USER.value


def install() -> None:
    event.listen(Base, "before_insert", _before_insert, propagate=True)
    event.listen(Base, "before_update", _before_update, propagate=True)
