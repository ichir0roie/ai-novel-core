#!/usr/bin/env python3
"""プロットのいつ。話の付いたプロットは話の時刻が正で、プロット自身の時刻は見取り図に置くためだけに持つ(揃えない)。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, select

from db.schema import Episode, Plot
from db.stamp import Stamp

# 話の付いたプロットは話の時刻、付かないプロットはプロットの時刻。`plots_select` の外側結合の上で使う
PLOT_START: Any = func.coalesce(Episode.start, Plot.start)
PLOT_END: Any = func.coalesce(Episode.end, Episode.start, Plot.end, Plot.start)


def plots_select() -> Select[Plot]:
    """話を外側結合したプロット。`PLOT_START`・`PLOT_END` で絞り・並べる。"""
    return select(Plot).outerjoin(Episode, Episode.plot_id == Plot.id)


def plot_span(plot: Plot) -> tuple[Stamp | None, Stamp | None]:
    """`Plot.episode` を読んだプロットのいつ(始まり、終わり)。"""
    if plot.episode is not None:
        return plot.episode.start, plot.episode.end
    return plot.start, plot.end


def plot_title(plot: Plot) -> str:
    """`Plot.episode` を読んだプロットの呼び名。話の付いたプロットは話の題。"""
    if plot.episode is not None:
        return f"話「{plot.episode.title}」"
    return f"プロット「{plot.name}」"
