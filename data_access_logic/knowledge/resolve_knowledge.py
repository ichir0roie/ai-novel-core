#!/usr/bin/env python3
"""
    ResolveKnowledge(episode_id=61).show()
    ResolveKnowledge(plot_id=120).show()

話かプロット(どちらか一つ)に出てきたアイデアの呼び名・場所の来歴(プロットに名前の出るアイデアと、プロットの場所・
プロットに名前の出る場所の来歴。話なら本文に出るものも)のうち、登場人物が知ったと読めるものを AI に挙げさせ、知る相手に足す。
知らないことは確かめず、書かない。いつ回してもよい(話を締めたあと・プロットを書いたあと・作者に頼まれたとき)。
`{"added": 足した知る相手の数, "rows": 出てきた行の数}` を返す。
"""
from __future__ import annotations

from ai.claude_code import ai_client
from data_access_logic.ai_client import AIClient
from data_access_logic.entrypoint import Entrypoint
from data_access_logic.flows.knowledge import resolve_knowledge
from data_access_logic.knowledge.models import KnowledgeScope, ResolvedKnowledge

__all__ = ["ResolveKnowledge"]


class ResolveKnowledge(Entrypoint):
    def __init__(self, episode_id: int | None = None, plot_id: int | None = None, ai: AIClient = ai_client):
        if (episode_id is None) == (plot_id is None):
            raise ValueError("episode_id か plot_id のどちらか一つを渡す")
        self.scope = KnowledgeScope(episode_id=episode_id, plot_id=plot_id)
        self.ai = ai

    def result(self) -> ResolvedKnowledge:
        return resolve_knowledge(self.scope, self.ai)
