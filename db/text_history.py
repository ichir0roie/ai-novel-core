#!/usr/bin/env python3
"""話の本文とプロットの文の履歴。`Episode.main_text` / `Plot.text` が変わる flush のたびに、直す前の文を
`episode_text_history` / `plot_text_history` に足す。

GUI の保存・Claude の入口・web のセッションの API の段は、どれも ORM の行を直して flush するので、入口ごとに書かなくても
ここを必ず通る。`update(Episode)` / `update(Plot)` の一括の書き込みは flush を通らないので、文をその形で直さない。
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import event
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from db.schema import Base, Episode, EpisodeTextHistory, Plot, PlotTextHistory


def _replaced(row: Base, key: str) -> str | None:
    """この flush で置き換えられる前の文。空だった(枠だけの話・文の無いプロット)か、同じ文を入れ直しただけなら None。"""
    history = getattr(sa_inspect(row).attrs, key).history
    if not history.has_changes():
        return None
    before = history.deleted[0] if history.deleted else None
    if not before or before == getattr(row, key):
        return None
    return before


def _before_flush(s: Session, _context: Any, _instances: Any) -> None:
    for row in list(s.dirty):
        if isinstance(row, Episode):
            before = _replaced(row, "main_text")
            if before is not None:
                s.add(EpisodeTextHistory(episode_id=row.id, main_text=before))
        elif isinstance(row, Plot):
            before = _replaced(row, "text")
            if before is not None:
                s.add(PlotTextHistory(plot_id=row.id, text=before))


def install() -> None:
    event.listen(Session, "before_flush", _before_flush)
