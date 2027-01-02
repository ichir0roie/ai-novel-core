"""入口・GUI から受けた値を行に書く。db が弾く値と、あり得ない期間を、どの欄が悪いかの分かる `ValueError` で先に止める。"""
from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import inspect as sa_inspect

from db.schema import Base
from db.stamp import Stamp

_PERIOD_COLUMNS = {"start", "time", "end"}


def write_values(record: Base, values: Iterable[tuple[str, Any]]) -> None:
    """`values` を書く。期間は、始まりか終わりがこの書き込みで変わったときだけ確かめる
    (前からおかしい行も、ほかの欄は直せるようにする)。"""
    columns = type(record).__table__.columns
    # 新しい行の空は、列の既定の値になる
    exists = bool(sa_inspect(record).persistent)
    moved = False
    for name, value in values:
        column = columns.get(name)
        if exists and value is None and column is not None and not column.nullable:
            raise ValueError(f"{record.__tablename__}.{name} は空にできない")
        moved |= name in _PERIOD_COLUMNS and getattr(record, name) != value
        setattr(record, name, value)
    if moved:
        check_period(Stamp.parse(getattr(record, "start", None) or getattr(record, "time", None)),
                     Stamp.parse(getattr(record, "end", None)), record.__tablename__)


def check_period(start: Stamp | None, end: Stamp | None, label: str) -> None:
    if start is not None and end is not None and end < start:
        raise ValueError(f"{label}: end({end})は start({start})より前にできない")
