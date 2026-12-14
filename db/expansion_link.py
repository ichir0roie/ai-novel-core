#!/usr/bin/env python3
"""展開(`db/expansion_scope.py`)の中で足した出来事に、その展開を結ぶ。

行の書き込みのたびに SQLAlchemy の mapper の事象(足す)で走るので、入口ごとに展開の id を書かなくてよい。
"""
from __future__ import annotations

from sqlalchemy import event

from db.expansion_scope import current
from db.schema import Event


def _before_insert(_mapper, _connection, target: Event) -> None:
    expansion_id = current()
    if expansion_id is not None:
        target.expansion_id = expansion_id


def install() -> None:
    event.listen(Event, "before_insert", _before_insert)
