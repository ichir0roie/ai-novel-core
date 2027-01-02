#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.record import MotivationChange
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode import outcomes
from data_access_logic.episode.outcomes import AppliedOutcomes, CharacterOutcome, OutcomesForm
from data_access_logic.episode.read_outcomes import applied_rows


class ApplyOutcomes(CommitEntrypoint):
    """本文を確定した話に、登場人物ごとの差分を AI を挟まずに入れる(`data_access_logic/episode/outcomes.py`)。
    `tool.episode_session apply` が、話を書くセッションの書いた差分・モチベーションの増減を集めて呼ぶ。

    渡した人物に、この話の差分の時刻から始まる来歴・関係の来歴・モチベーション・癖の行がもうあれば、二重になるので入れずに断る。
    手で足した行・同じ時刻に終わる別の話の行と分かっていて入れるときだけ、`allow_existing` を付ける。"""

    def __init__(self, episode_id: int, outcomes: list[CharacterOutcome],
                 motivations: list[MotivationChange] | None = None, allow_existing: bool = False):
        self.form = OutcomesForm(episode_id=episode_id, outcomes=outcomes, motivations=motivations or [])
        self.allow_existing = allow_existing

    def execute(self, s: Session) -> AppliedOutcomes:
        if not self.allow_existing:
            self._refuse_applied(s)
        return outcomes.apply_outcomes(s, self.form)

    def _refuse_applied(self, s: Session) -> None:
        character_ids = {row.character_id for row in [*self.form.outcomes, *self.form.motivations]}
        found = applied_rows(s, self.form.episode_id, character_ids)
        if found:
            lines = "\n".join(f"- {row.kind} id={row.id} {row.character}: {row.text}" for row in found)
            raise ValueError(f"話 id={self.form.episode_id} の差分は、もう入っているらしい。足りない所・違う所は、入口で一行ずつ足す・直す"
                             f"(作り直すなら `ClearOutcomes` で外す。別の事で足した行なら `allow_existing` を付けて入れる):\n{lines}")
