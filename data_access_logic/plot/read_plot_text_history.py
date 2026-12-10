#!/usr/bin/env python3
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.material import Material
from data_access_logic.query import common_query
from db.schema import Plot, PlotTextHistory


class PlotTextVersion(Material):
    id: int
    # この文が置き換えられた時刻
    created_at: datetime
    # 直す前のプロットの文
    text: str


class ReadPlotTextHistory(SessionEntrypoint):
    """プロットの文の履歴を、新しい順に `version_count` 件読む。一件は、直す前の文と、それを直した時刻。今の文は含まない。
    Claude がプロットを整理して書き戻す前の、作者の書いたままの文もここで読める。"""

    def __init__(self, plot_id: int, version_count: int = 3):
        self.plot_id = plot_id
        self.version_count = version_count

    def execute(self, s: Session) -> list[PlotTextVersion]:
        common_query.get_row(s, Plot, self.plot_id)
        rows = s.scalars(select(PlotTextHistory).where(PlotTextHistory.plot_id == self.plot_id)
                         .order_by(PlotTextHistory.id.desc()).limit(self.version_count)).all()
        return [PlotTextVersion.model_validate(row) for row in rows]
