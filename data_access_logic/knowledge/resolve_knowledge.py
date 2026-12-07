#!/usr/bin/env python3
"""
    ResolveKnowledge(episode_id=61).show()

話の前に、登場人物ごとに、まだ知る相手に入っていないアイデアの呼び名・場所の来歴(プロットに名前の出るアイデアと、
話の場所・その上の場所・プロットに名前の出る場所の来歴)を知っているかを AI に決めさせ、知っている行に知る相手を足す。
`{"added": 足した知る相手の数, "judged": 決めた行の数}` を返す。知らないと決めた行は書かず、次の話でまた決める。
"""
from __future__ import annotations

from ai.claude_code import ai_client
from data_access_logic.ai_client import AIClient
from data_access_logic.entrypoint import Entrypoint
from data_access_logic.flows.knowledge import resolve_knowledge
from data_access_logic.knowledge.models import ResolvedKnowledge

__all__ = ["ResolveKnowledge"]


class ResolveKnowledge(Entrypoint):
    def __init__(self, episode_id: int, ai: AIClient = ai_client):
        self.episode_id = episode_id
        self.ai = ai

    def result(self) -> ResolvedKnowledge:
        return resolve_knowledge(self.episode_id, self.ai)
