#!/usr/bin/env python3
"""プロットのいつ。話の題・時刻も話のプロットが持つので、話の付いたプロットも付かないプロットもプロット自身の時刻を使う。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, select

from db.schema import Plot
from db.stamp import Stamp

# 一点のプロットは始まりを終わりにする
PLOT_START: Any = Plot.start
PLOT_END: Any = func.coalesce(Plot.end, Plot.start)


def plots_select() -> Select[Plot]:
    """プロット。`PLOT_START`・`PLOT_END` で絞り・並べる。"""
    return select(Plot)


def start_order(plot: Plot) -> tuple[bool, Stamp | int, int]:
    """プロットを始まりの早い順に並べる鍵。時刻の無いプロットは後ろに id 順。"""
    return (plot.start is None, plot.start or 0, plot.id)


def plot_span(plot: Plot) -> tuple[Stamp | None, Stamp | None]:
    """プロットのいつ(始まり、終わり)。"""
    return plot.start, plot.end


def plot_title(plot: Plot) -> str:
    """`Plot.episode` を読んだプロットの呼び名。話の付いたプロットは話として呼ぶ(話の題はプロットの名前)。"""
    if plot.episode is not None:
        return f"話「{plot.name}」"
    return f"プロット「{plot.name}」"
