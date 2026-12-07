"""本文・来歴を知る相手の行(`db/schema.py` の `KnowerMixin`)。入口の引数とレスポンスの両方に使う。"""
from collections.abc import Sequence
from typing import Annotated

from pydantic import ConfigDict
from sqlalchemy.orm import Session

from data_access_logic.material import Form, Material, Named, References, Timestamp
from db.schema import Character, KnowerMixin
from db.stamp import Stamp


class KnowerRow(Form):
    """知る人物の行(id と知られる側への外部キーは持たない。今ある行とは知る人物で対応させる)。"""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    knower_id: Annotated[int, References("character")]
    # 知った時刻。空なら、知る人物の生まれが入る
    start: Timestamp | None = None


class KnowerMaterial(Material):
    """知る人物を名前で持つ。語り部と本文を書く Claude の材料に、誰が知っているかを添える。"""

    knower: Named
    start: Timestamp | None = None


def knowers_at(s: Session, knowers: Sequence[KnowerMixin], time: Stamp) -> list[KnowerMaterial]:
    """その時刻までに知った相手。先に知る相手を書き足しても、それより前の話には出ない。

    知る人物は知られる人物自身のことが多く、リレーションで読むと populate_existing で読み直した人物の子の行が
    読んでいないことに戻るので、`s.get` で引く。"""
    return [KnowerMaterial(knower=s.get_one(Character, knower.knower_id), start=knower.start)
            for knower in knowers if knower.start is None or knower.start <= time]


def secret_for_prompt(knowers: list[KnowerMaterial]) -> str:
    """本文を書く Claude には、誰がいつ知ったかの一覧でなく、知る相手が誰に限られた行(秘密)かだけを渡す。
    人物の来歴・スキルの来歴だけに使う(アイデアの呼び名と場所の来歴の知る相手は、話に出た人物の分しか決めていないので、
    知る相手が限られていても秘密とは言えない)。"""
    names = list(dict.fromkeys(knower.knower.name for knower in knowers if knower.knower.name))
    return f"{'・'.join(names)}だけが知る" if names else "作中の誰も知らない"
