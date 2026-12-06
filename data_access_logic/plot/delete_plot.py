#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.plot.record import DeletedPlot
from data_access_logic.query import common_query
from db.schema import Plot


class DeletePlot(CommitEntrypoint):
    """プロットを消す。子のプロットが残っていれば止まる。話に付いていたプロットを消すと、話はプロットの無い枠になる。"""

    def __init__(self, plot_id: int):
        self.plot_id = plot_id

    def execute(self, s: Session) -> DeletedPlot:
        record = common_query.get_row(s, Plot, self.plot_id)
        child_id = s.scalar(select(Plot.id).where(Plot.parent_plot_id == record.id).limit(1))
        if child_id is not None:
            raise ValueError(f"plot_id={record.id} には子のプロット(id={child_id})が残っている。先に消すか付け替える")
        deleted = DeletedPlot.model_validate(record)
        s.delete(record)
        return deleted
