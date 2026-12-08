#!/usr/bin/env python3
"""知る相手を足す db の段(`data_access_logic/step.py`)。流れ(`data_access_logic/flows/knowledge.py`)が呼ぶ。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic.knowledge import targets
from data_access_logic.knowledge.models import KnowersForm, KnowledgeScope, KnowledgeTargets
from data_access_logic.step import db_step


@db_step
def knowledge_targets(s: Session, form: KnowledgeScope) -> KnowledgeTargets:
    return targets.knowledge_targets(s, form.episode_id, form.plot_id)


@db_step
def save_knowers(s: Session, form: KnowersForm) -> int:
    return targets.save_knowers(s, form.time, form.knowers)
