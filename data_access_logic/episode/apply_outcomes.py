#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.character.record import MotivationChange
from data_access_logic.entrypoint import CommitEntrypoint
from data_access_logic.episode import outcomes
from data_access_logic.episode.outcomes import AppliedOutcomes, CharacterOutcome, OutcomesForm


class ApplyOutcomes(CommitEntrypoint):
    """本文を確定した話に、登場人物ごとの差分を AI を挟まずに入れる(`data_access_logic/episode/outcomes.py`)。
    `tool.episode_session apply` が、話を書くセッションの書いた差分・モチベーションの増減を集めて呼ぶ。"""

    def __init__(self, episode_id: int, outcomes: list[CharacterOutcome],
                 motivations: list[MotivationChange] | None = None):
        self.form = OutcomesForm(episode_id=episode_id, outcomes=outcomes, motivations=motivations or [])

    def execute(self, s: Session) -> AppliedOutcomes:
        return outcomes.apply_outcomes(s, self.form)
