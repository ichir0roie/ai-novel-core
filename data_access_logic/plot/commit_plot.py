#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.plot import steps
from data_access_logic.plot.chain import check_parents
from data_access_logic.plot.form import PlotForm
from data_access_logic.plot.record import PlotRecord


class CommitPlot(CommitEntrypoint):
    """プロットを足す・直す。`id` を渡せば渡した欄だけを直す。親のプロット・登場人物・名前だけ出る人物は、渡したときだけまるごと置き換える。
    話の付いたプロットの名前・時刻は、話の題・時刻になる。"""

    def __init__(self, plot: PlotForm):
        self.plot = plot

    def execute(self, s: Session) -> PlotRecord:
        return steps.commit_plot(s, self.plot)

    def verify(self, s: Session) -> None:
        if self.plot.id is not None and self.plot.parent_plot_ids is not None:
            check_parents(s, self.plot.id)
