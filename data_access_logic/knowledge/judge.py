"""人物ごとに、まだ知る相手に入っていない行を知っているかを AI に決めさせる(db に触らない)。"""
from __future__ import annotations

import logging

from data_access_logic.ai_client import AIClient
from data_access_logic.knowledge.models import Judged, JudgedSerialized, KnowledgeDraft, NewKnower
from data_access_logic.material import Timestamp
from db.schema import StyleScope

logger = logging.getLogger(__name__)

_SYSTEM = """作者の目で、物語の人物が、いまの時刻に、挙げた行(アイデアの呼び名と場所の来歴)を知っているかを決める。

材料:
- いま: 話の時刻と場所
- 人物: 名前・年齢・芯(人物像)・住まいの移り変わり(古い順。場所・いつから・いつまで・その間の年齢。いつまでが空なら今も住む)・直近の来歴
- 行: 番号・種類・名前・中身・効く場所(空ならどこでも)・いつから・いつまで。アイデアの呼び名には、本質の名前と本質も付く

決め方:
- 行ごとに、知っているか(known)と、知っているなら知った時刻(learned_at)を一つずつ答える。すべての番号に答える
- 本質は作者だけが読む。その物事が世の中にどれだけ知られているか、誰なら知りうるかの見立てにだけ使う。人物が知るのは、行の名前と中身まで
- 行を知っているとは、中身に書かれたことを知っていること。中身に、その人物が知りえないこと(作中の人の知らない真相・世界の仕組み)が混じっていれば、知らないとする
- 住まい・年齢・芯・来歴から、その人物がその物事に触れてきたかで決める。住んだ土地の長さ・離れてからの年月・その頃の年齢・職や身分・旅の途中かを見る
- 知った時刻は、行の「いつから」より前にしない。いまの時刻より後にもしない。分からなければ年だけにする"""


def knowledge_draft(ai: AIClient, judged: Judged, time: Timestamp, place: str | None) -> list[NewKnower] | None:
    """知っていると決めた行の知る相手。AI が答えなければ None。"""
    request = JudgedSerialized(**judged.model_dump(), time=time, place=place)
    draft = ai.generate(
        "\n".join([request.model_dump_json(indent=2),
                   "この人物が、いまの時刻に、それぞれの行を知っているかを決める。"]),
        KnowledgeDraft, system=_SYSTEM, style_scope=StyleScope.KNOWLEDGE)
    if draft is None:
        return None
    knowers = []
    for decision in draft.decisions:
        if not 1 <= decision.number <= len(judged.rows):
            logger.warning(f"人物 id={judged.character_id} の答えの番号 {decision.number} は行に無い")
            continue
        if decision.known and decision.learned_at:
            row = judged.rows[decision.number - 1]
            knowers.append(NewKnower(table=row.table, row_id=row.id, knower_id=judged.character_id,
                                     start=decision.learned_at))
    return knowers
