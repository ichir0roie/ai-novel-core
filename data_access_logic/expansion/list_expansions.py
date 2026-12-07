#!/usr/bin/env python3
"""世界の展開を新しい順に並べる。

    ListExpansions(limit=20, mode="character").show()
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.expansion.record import ExpansionRecord
from data_access_logic.query import expansion_query


class ListExpansions(SessionEntrypoint):
    def __init__(self, limit: int = 50, status: str | None = None, mode: str | None = None,
                 actor_id: int | None = None):
        self.limit = limit
        self.status = status
        self.mode = mode
        self.actor_id = actor_id

    def execute(self, s: Session) -> list[ExpansionRecord]:
        rows = s.scalars(expansion_query.expansions_select(self.limit, self.status, self.mode, self.actor_id)).all()
        return [ExpansionRecord.model_validate(row) for row in rows]
