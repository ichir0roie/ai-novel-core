#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ai.instructions.materials import KNOWLEDGE_NOTES
from data_access_logic.character.knowledge import KnowledgeSerialized, knowing_time, knowledge_of
from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.query import common_query
from db.schema import Episode, PlotCharacter
from db.stamp import Stamp


class ReadKnowledge(SessionEntrypoint):
    """人物役が、話のセッションでいる時刻に知ることのできるデータを読む。本文・来歴は、その人物が知る相手に入ったものだけ。
    アイデアは、知っているもののうち、話のプロットに名前が出るものだけ(ほかは `ReadKnownIdeas` で語から引く)。
    知っている人物(外見・芯・来歴)は、関係のある人物のうち、話の登場人物・名前だけ出る人物だけ。
    時刻は `time`、渡さなければ話の時刻。人物役には年の数を渡さない(今の時刻は月日・時間帯・時で頭の「いま」に入り、
    物事の古さは今からの隔たりで入る。`character/time_sense.py`)ので、`tool.episode_session` が手番のファイルにある
    その人物の一番新しい手番の時刻を渡す。
    話を渡さず `time` だけを渡せば、その時刻で読む(スキル `call-character` で歳を言って呼ぶとき)。プロットが無いので、アイデアは入らない。
    知っている人物は、関係のある人物すべて。
    自分が居合わせた出来事は、その時刻までのものが新しいほうから決まった件数だけ入る(新しいものは本文、前のものは要約)。
    自分のモチベーションは、効いている行と終わった行(昔のモチベーション)を合わせて強い順に決まった件数だけ入る。
    話を渡したときは、その場にいない相手との関係の行は来歴を落とす。頭に材料の読み方が入る。
    もう終わった関係は「昔の関係」に分け、話の登場人物・名前だけ出る人物と、プロットに名前の出る相手の分だけ入る(ほかは `ReadKnownIdeas` で名前から引く)。"""

    def __init__(self, character_id: int, episode_id: int | None = None, time: Stamp | str | None = None):
        self.character_id = character_id
        self.episode_id = episode_id
        self.time = time

    def execute(self, s: Session) -> KnowledgeSerialized:
        plot_text = ""
        scene_ids = None
        if self.episode_id is not None:
            episode = common_query.get_row(s, Episode, self.episode_id)
            plot_text = episode.plot_text
            scene_ids = set(s.scalars(
                select(PlotCharacter.character_id).where(PlotCharacter.plot_id == episode.plot_id)).all())
        return knowledge_of(s, self.character_id, knowing_time(s, self.episode_id, self.time), plot_text, scene_ids,
                            self.episode_id, with_events=True, with_motivations=True, trim_relations=True,
                            with_past_relations=True,
                            notes=KNOWLEDGE_NOTES)
