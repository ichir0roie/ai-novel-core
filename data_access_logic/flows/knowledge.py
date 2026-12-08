#!/usr/bin/env python3
"""話・プロットに出てきたアイデアの呼び名・場所の来歴のうち、登場人物が知ったものを AI に挙げさせ、知る相手に足す流れ。

知っていることだけを足し、知らないことは確かめない。話・プロットごとに AI を一回呼ぶ。db の段は `data_access_logic/knowledge/steps.py`。
"""
from __future__ import annotations

import logging

from ai.claude_code import ai_client
from data_access_logic.ai_client import AIClient
from data_access_logic.caller import call
from data_access_logic.knowledge import judge
from data_access_logic.knowledge import steps as knowledge_steps
from data_access_logic.knowledge.models import KnowersForm, KnowledgeScope, ResolvedKnowledge
from db.writer import generated

logger = logging.getLogger(__name__)


@generated()
def resolve_knowledge(scope: KnowledgeScope, ai: AIClient = ai_client) -> ResolvedKnowledge:
    """`ResolveKnowledge` に当たる。"""
    targets = call(knowledge_steps.knowledge_targets, scope)
    if not targets.rows or not targets.cast:
        return ResolvedKnowledge(added=0, rows=len(targets.rows))
    knowers = judge.learned_draft(ai, targets)
    if knowers is None:
        logger.warning(f"{scope.model_dump(exclude_none=True)} の知った行を挙げられなかった")
        return ResolvedKnowledge(added=0, rows=len(targets.rows))
    added = call(knowledge_steps.save_knowers, KnowersForm(time=targets.time, knowers=knowers))
    logger.info(f"{scope.model_dump(exclude_none=True)} に出てきた{len(targets.rows)}行に、知る相手を{added}件足した")
    return ResolvedKnowledge(added=added, rows=len(targets.rows))
