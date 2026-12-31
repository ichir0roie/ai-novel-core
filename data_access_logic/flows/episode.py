#!/usr/bin/env python3
"""Claude が自分で書くための材料の読み出しと、話の要約を揃える流れ。

db の段は `data_access_logic/episode/steps.py`。
話のプロットを AI の流れに書かせる段は置かない。
"""
from __future__ import annotations

from ai.claude_code import ai_client
from data_access_logic.ai_client import AIClient
from data_access_logic.episode import steps as episode_steps
from data_access_logic.episode.models import EpisodeBriefSerialized
from data_access_logic.flows.summary import rewrite_episode_summaries
from data_access_logic.idea.search import keywords_of
from data_access_logic.step import RowId
from data_access_logic.caller import call


def summarize_episodes(episode_id: int | None, ai: AIClient = ai_client) -> int:
    """`SummarizeEpisodes` に当たる。"""
    if episode_id is None:
        return rewrite_episode_summaries(ai, None)
    targets = call(episode_steps.cast_episode_targets, RowId(id=episode_id))
    return rewrite_episode_summaries(ai, [episode_id, *targets.episode_ids])


def read_episode_brief(episode_id: int, ai: AIClient = ai_client) -> EpisodeBriefSerialized:
    """`ReadEpisodeBrief` に当たる。前の話の概要・出来事の要約は作り直さず、そのときのまま読む。
    設定は、プロット・今の本文から AI が挙げた語で引く。語の数を AI が絞るので、元ごとに挙げさせる。"""
    targets = call(episode_steps.brief_targets, RowId(id=episode_id))
    keywords = [keyword for text in targets.word_sources for keyword in keywords_of(text, ai)]
    return EpisodeBriefSerialized.model_validate(call(episode_steps.episode_brief, episode_steps.BriefForm(
        episode_id=episode_id, keywords=keywords)))
