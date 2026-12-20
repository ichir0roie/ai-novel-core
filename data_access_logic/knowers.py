"""本文・来歴を知る相手の行(`db/schema.py` の `KnowerMixin`)。入口の引数とレスポンスの両方に使う。"""
from collections.abc import Iterable, Sequence
from typing import Annotated

from pydantic import ConfigDict
from sqlalchemy import select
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


def knower_names(s: Session, knower_lists: Iterable[Sequence[KnowerMixin]]) -> dict[int, str | None]:
    """知る人物の id と名前。材料一つぶんの行の知る相手をまとめて一つの問いで引く(行ごとに引くと、材料一つで数百の問いになる)。

    id と名前だけを列で引く。人物の行として読むと、selectin の子の行(来歴・居場所など)まで一人ごとに読む。
    リレーションで読むと populate_existing で読み直した人物の子の行が読んでいないことに戻る。"""
    ids = {knower.knower_id for knowers in knower_lists for knower in knowers}
    if not ids:
        return {}
    return dict(s.execute(select(Character.id, Character.name).where(Character.id.in_(ids))).all())


def knowers_at(names: dict[int, str | None], knowers: Sequence[KnowerMixin], time: Stamp) -> list[KnowerMaterial]:
    """その時刻までに知った相手。先に知る相手を書き足しても、それより前の話には出ない。`names` は `knower_names` で引いたもの。"""
    return [KnowerMaterial(knower=Named(id=knower.knower_id, name=names[knower.knower_id]), start=knower.start)
            for knower in knowers if knower.start is None or knower.start <= time]


def secret_for_prompt(knowers: list[KnowerMaterial]) -> str:
    """本文を書く Claude には、誰がいつ知ったかの一覧でなく、知る相手が誰に限られた行(秘密)かだけを渡す。
    人物の来歴・スキルの来歴だけに使う(アイデアの呼び名と場所の来歴の知る相手は、話に出た人物の分しか決めていないので、
    知る相手が限られていても秘密とは言えない)。"""
    names = list(dict.fromkeys(knower.knower.name for knower in knowers if knower.knower.name))
    return f"{'・'.join(names)}だけが知る" if names else "作中の誰も知らない"
