#!/usr/bin/env python3
"""人物を選ぶモーダル(プロットの登場人物・名前だけ出る人物、出来事の当事者)の候補。

検索語が無ければ、章のプロットのうち時刻までに始まるものに登場した人物だけを出す。検索語があれば、時刻に生きている人物から探す。
どちらも、章での登場の回数・全体での登場の回数の多い順に並べる。選んである人物は、名前を出すためにいつも先頭に出す。
一回の問い合わせで、並びと名前と誕生をまとめて引く。
"""
from __future__ import annotations

from sqlalchemy import and_, false, func, or_, select, true
from sqlalchemy.orm import Session

from data_access_logic.label import label_of
from data_access_logic.story import scope
from db.schema import Character, CharacterParameter, Plot, PlotCharacter
from db.stamp import Stamp, using_calendar
from gui.api.models import Option

# 選んである人物のほかに出す人数の上限
_LIMIT = 300


def character_candidates(s: Session, story_id: int | None, at: Stamp | None, q: str | None,
                         ids: list[int]) -> list[Option]:
    """`story_id` の章で `at` までに登場した人物(`q` が無いとき)か、`at` に生きている人物のうち `q` に当たる人物と、`ids` の人物"""
    if story_id is None:
        in_chapter = false()
    else:
        in_chapter = Plot.story_id == story_id if at is None else and_(Plot.story_id == story_id, Plot.start <= at)
    # 名前だけ出る人物は登場に数えない
    counts = (select(PlotCharacter.character_id,
                     func.count().filter(in_chapter).label("chapter"),
                     func.count().label("total"))
              .join(Plot, Plot.id == PlotCharacter.plot_id)
              .where(PlotCharacter.mentioned.is_(False))
              .group_by(PlotCharacter.character_id).subquery())
    # 誕生は人物の性格などの行の一番早い start(`Character.start`)
    births = (select(CharacterParameter.character_id, func.min(CharacterParameter.start).label("born"))
              .group_by(CharacterParameter.character_id).subquery())
    chapter = func.coalesce(counts.c.chapter, 0)
    alive = true() if at is None else and_(or_(births.c.born.is_(None), births.c.born <= at),
                                            or_(Character.end.is_(None), Character.end > at))
    # 検索は名前(と id)だけに当てる。説明文にも当てると、名前を挙げられただけの人物まで並ぶ
    named = or_(Character.name.contains(q, autoescape=True), Character.reading.contains(q, autoescape=True)) if q else None
    matched = (or_(named, Character.id == int(q)) if q.isdigit()
               else named) if q else chapter > 0
    rows = s.execute(
        select(Character, births.c.born)
        .outerjoin(counts, counts.c.character_id == Character.id)
        .outerjoin(births, births.c.character_id == Character.id)
        .where(or_(and_(matched, alive), Character.id.in_(ids)))
        .order_by(Character.id.in_(ids).desc(), chapter.desc(), func.coalesce(counts.c.total, 0).desc(),
                  Character.main_character.desc(), Character.id)
        .limit(_LIMIT + len(ids))).all()
    return [Option(id=row.id, label=label_of(Character, row), born=_born_text(s, row, born)) for row, born in rows]


def _born_text(s: Session, character: Character, born: Stamp | None) -> str | None:
    """誕生は人物の暦で書く(画面は、話の時刻と同じ暦の桁どうしで歳を数える)"""
    if born is None:
        return None
    with using_calendar(scope.calendar_of(s, character.custom_stamp_id)):
        return str(born)
