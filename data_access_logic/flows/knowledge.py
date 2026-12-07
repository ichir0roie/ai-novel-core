#!/usr/bin/env python3
"""話の前に、登場人物がアイデアの呼び名・場所の来歴を知っているかを AI に決めさせ、知る相手を足す流れ。

人物ごとに AI を一回呼び、得たその場で書き戻す。db の段は `data_access_logic/knowledge/steps.py`。
"""
from __future__ import annotations

import logging

from ai.claude_code import ai_client
from data_access_logic.ai_client import AIClient
from data_access_logic.caller import call
from data_access_logic.knowledge import judge
from data_access_logic.knowledge import steps as knowledge_steps
from data_access_logic.knowledge.models import KnowersForm, ResolvedKnowledge
from data_access_logic.step import RowId
from db.writer import generated

logger = logging.getLogger(__name__)


@generated()
def resolve_knowledge(episode_id: int, ai: AIClient = ai_client) -> ResolvedKnowledge:
    """`ResolveKnowledge` に当たる。"""
    targets = call(knowledge_steps.knowledge_targets, RowId(id=episode_id))
    added = 0
    judged = 0
    for character in targets.judged:
        knowers = judge.knowledge_draft(ai, character, targets.time, targets.place)
        if knowers is None:
            logger.warning(f"人物 id={character.character_id} の知る相手を決められなかった。次の話でまた決める")
            continue
        added += call(knowledge_steps.save_knowers, KnowersForm(time=targets.time, knowers=knowers))
        judged += len(character.rows)
    logger.info(f"話 id={episode_id} の登場人物{len(targets.judged)}人の{judged}行を決め、知る相手を{added}件足した")
    return ResolvedKnowledge(added=added, judged=judged)
