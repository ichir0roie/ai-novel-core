"""話・プロットに出てきた行のうち、登場人物が知ったものを AI に挙げさせる(db に触らない)。"""
from __future__ import annotations

import json
import logging

from data_access_logic.ai_client import AIClient
from data_access_logic.knowledge.models import KnowledgeTargets, LearnedDraft, NewKnower
from db.schema import StyleScope

logger = logging.getLogger(__name__)

_SYSTEM = """作者の目で、話・プロットで起きたことを読み、登場人物が、そこに出てきた行(アイデアの呼び名と場所の来歴)のどれを知ったかを挙げる。

材料:
- いま: 話・プロットの終わりの時刻と場所
- 起きたこと: プロット(話なら本文も)
- 人物: 番号・名前・年齢・芯(人物像)・住まいの移り変わり(古い順。いつまでが空なら今も住む)
- 行: 番号・種類・名前・中身・効く場所(空ならどこでも)・いつから・いつまで・もう知っている人物。アイデアの呼び名には、本質の名前と本質も付く

挙げ方:
- 知ったと読める組(人物と行)だけを挙げる。起きたことの中で、その人物が行の名前・中身を口にした・聞いた・見た・使った組と、前から知っていると読める組。読めない組は挙げない
- 本質は作者だけが読む。人物が知るのは、行の名前と中身まで
- 行を知るとは、中身に書かれたことを知ること。中身に、その人物が知りえないこと(作中の人の知らない真相・世界の仕組み)が混じっていれば挙げない
- もう知っている人物は挙げない
- 前から知っていたかは、起きたことに加えて、年齢・芯・住まいから読む(その土地で育った人が土地の呼び名・出来事を知っている、など)
- 知った時刻は、起きたことの中で初めて知ったなら空にする(いまの時刻になる)。前から知っていたと読めるなら、その頃を年/月/日 か年だけで書く"""


def learned_draft(ai: AIClient, targets: KnowledgeTargets) -> list[NewKnower] | None:
    """知ったと挙げた組の知る相手。AI が答えなければ None。"""
    draft = ai.generate(
        "\n".join([json.dumps(targets.for_prompt(), ensure_ascii=False, indent=2), "登場人物が、出てきた行のどれを知ったかを挙げる。"]),
        LearnedDraft, system=_SYSTEM, style_scope=StyleScope.KNOWLEDGE)
    if draft is None:
        return None
    now = str(targets.time)
    knowers = []
    for learned in draft.learned:
        if not (1 <= learned.character <= len(targets.cast) and 1 <= learned.row <= len(targets.rows)):
            logger.warning(f"答えの組(人物 {learned.character}・行 {learned.row})は材料に無い")
            continue
        member = targets.cast[learned.character - 1]
        row = targets.rows[learned.row - 1]
        if member.character_id in row.knower_ids:
            continue
        knowers.append(NewKnower(table=row.table, row_id=row.id, knower_id=member.character_id,
                                 start=learned.learned_at or now))
    return knowers
