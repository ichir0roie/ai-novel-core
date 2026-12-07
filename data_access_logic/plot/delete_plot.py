#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.plot.record import DeletedPlot
from data_access_logic.query import common_query
from db.schema import Episode, Plot, PlotLink


class DeletePlot(CommitEntrypoint):
    """プロットを消す。子のプロットが残っているか、話が付いていれば止まる(話はいつもプロットを持つ)。"""

    def __init__(self, plot_id: int):
        self.plot_id = plot_id

    def execute(self, s: Session) -> DeletedPlot:
        record = common_query.get_row(s, Plot, self.plot_id)
        child_id = s.scalar(select(PlotLink.child_plot_id).where(PlotLink.parent_plot_id == record.id).limit(1))
        if child_id is not None:
            raise ValueError(f"plot_id={record.id} には子のプロット(id={child_id})が残っている。先に消すか、子の親から外す")
        episode_id = s.scalar(select(Episode.id).where(Episode.plot_id == record.id))
        if episode_id is not None:
            raise ValueError(f"plot_id={record.id} には話 id={episode_id} が付いている。先に話を消す")
        deleted = DeletedPlot.model_validate(record)
        s.delete(record)
        return deleted
