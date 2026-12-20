#!/usr/bin/env python3
from __future__ import annotations

from collections.abc import Collection

from sqlalchemy import ColumnElement, Select, and_, false, func, or_, select, true
from sqlalchemy.orm import aliased

from data_access_logic.query.period import alive_at, dated_alive_at
from db.schema import Embedding, EmbeddingPart, Idea, IdeaHistory
from db.stamp import Stamp


def _placed(row: type[IdeaHistory], location_ids: Collection[int]) -> ColumnElement[bool]:
    return or_(row.location_id.is_(None), row.location_id.in_(list(location_ids)))


def idea_in_scope(location_ids: Collection[int] | None = None, time: Stamp | None = None) -> ColumnElement[bool]:
    """`location_ids` は現在地から最上位までの場所(`common_query.idea_scope_ids`)。

    アイデアの効く場所・時期は本体に持たず、履歴の行で持つ。場所・期間の当たる行が一つでもあれば効く。
    `time` を渡したときは、始まり(`start`)の決まった行が `time` に掛かるものだけが当たる。
    その時刻にもうあるのかが分からないアイデアを渡すと、後の時代の設定が前の時代に紛れ込むので、
    始まりの空いた行しか無いアイデアと、履歴の行の無いアイデアは時期未定として外す。
    `time` を渡さなければ、履歴の行の無いアイデアはどこでも効く。
    """
    if location_ids is None and time is None:
        return true()
    # 呼び名の検索で外側の問い合わせが IdeaHistory を結合していても、それと混ざらないよう別名にする
    row = aliased(IdeaHistory)
    rows = select(row.id).where(row.idea_id == Idea.id).correlate(Idea)
    placed = []
    if location_ids is not None:
        placed.append(_placed(row, location_ids))
    if time is not None:
        placed.append(dated_alive_at(row, time))
        return rows.where(*placed).exists()
    return or_(~rows.exists(), rows.where(*placed).exists())


def history_in_scope(location_ids: Collection[int] | None = None, time: Stamp | None = None) -> ColumnElement[bool]:
    """履歴(呼び名)は、場所・時代の列が空ならどこでも・いつでも使う。
    `location_ids` / `time` を渡さなければ、その列が空の履歴だけに当たる。
    """
    location = IdeaHistory.location_id.is_(None)
    if location_ids is not None:
        location = or_(location, IdeaHistory.location_id.in_(list(location_ids)))
    if time is None:
        period = and_(IdeaHistory.start.is_(None), IdeaHistory.end.is_(None))
    else:
        period = alive_at(IdeaHistory, time)
    return and_(location, period)


def histories_select(essence_ids: Collection[int], location_ids: Collection[int] | None = None,
                        time: Stamp | None = None) -> Select:
    return (select(IdeaHistory)
            .where(IdeaHistory.idea_id.in_(list(essence_ids)), history_in_scope(location_ids, time))
            .order_by(IdeaHistory.start.desc().nulls_last(), IdeaHistory.id))


def _history_matchable(location_ids: Collection[int] | None, time: Stamp | None) -> ColumnElement[bool]:
    """語・意味で照らす呼び名の行。渡した場所・時刻でだけ絞る(`history_in_scope` と違い、渡さなければ、場所・期間の
    入った行も照らす。この作品の呼び名の行はたいてい場所と始まりを持つので、そこで絞ると照らす相手がほとんど残らない)。"""
    conditions = []
    if location_ids is not None:
        conditions.append(_placed(IdeaHistory, location_ids))
    if time is not None:
        conditions.append(alive_at(IdeaHistory, time))
    return and_(true(), *conditions)


def idea_narrowed(story_ids: Collection[int] | None = None, custom_stamp_id: int | None = None) -> ColumnElement[bool]:
    """`story_ids` の作品(作品の無いアイデアも)と、`custom_stamp_id` の暦のアイデア。渡さない方では絞らない。"""
    conditions = []
    if story_ids is not None:
        conditions.append(or_(Idea.story_id.is_(None), Idea.story_id.in_(list(story_ids))))
    if custom_stamp_id is not None:
        conditions.append(Idea.custom_stamp_id == custom_stamp_id)
    return and_(true(), *conditions)


def ideas_by_keywords_select(keywords: Collection[str], location_ids: Collection[int] | None = None,
                             time: Stamp | None = None, with_text: bool = True,
                             narrowed: ColumnElement[bool] | None = None) -> Select:
    """名前(と `with_text` なら本文)に `keywords` のどれかを含むアイデア。名前・本文は、基本の名前・本文と、
    その場所・時代の作中の呼び名 `IdeaHistory` の名前・受け止め方。呼び名を左外部結合するので、呼び名の無いアイデアも
    (基本の名前・本文で当たれば)漏れない。`narrowed`(`idea_narrowed`)を渡すと、それに当たるアイデアに絞る。"""
    keywords = [keyword for keyword in keywords if keyword]
    if not keywords:
        return select(Idea).where(false())
    essence_hit = or_(*(Idea.name.contains(keyword, autoescape=True) for keyword in keywords),
                      *(Idea.text.contains(keyword, autoescape=True) for keyword in keywords if with_text))
    history_hit = and_(
        or_(*(IdeaHistory.name.contains(keyword, autoescape=True) for keyword in keywords),
           *(IdeaHistory.detail.contains(keyword, autoescape=True) for keyword in keywords if with_text)),
        _history_matchable(location_ids, time))
    # 呼び名の行で当たっても、アイデアそのものが場所・時代の外なら返さない
    return (select(Idea)
            .outerjoin(IdeaHistory, IdeaHistory.idea_id == Idea.id)
            .where(or_(essence_hit, history_hit), idea_in_scope(location_ids, time), true() if narrowed is None else narrowed)
            .distinct()
            .order_by(Idea.id))


def ideas_by_vector_select(vector: list[float], model: str, parts: Collection[EmbeddingPart],
                           location_ids: Collection[int] | None = None, time: Stamp | None = None,
                           narrowed: ColumnElement[bool] | None = None) -> Select:
    """`(アイデアの id, 一番近い部分のコサイン類似度)` を、近い順に。比べるのは `model` の埋め込みのうち `parts` の部分で、
    呼び名の行は渡した場所・時刻で効くもの(`_history_matchable`)。アイデアそのものが場所・時代と `narrowed` の外なら返さない。
    索引は張らず全件と比べる(数千行なら速く、近似の索引だと where で絞ったときに当たりを取りこぼす)。"""
    idea_id = func.coalesce(Embedding.idea_id, IdeaHistory.idea_id)
    similarity = func.max(1 - Embedding.embedding.cosine_distance(vector))
    return (select(Idea.id, similarity)
            .select_from(Embedding)
            .outerjoin(IdeaHistory, IdeaHistory.id == Embedding.idea_history_id)
            .join(Idea, Idea.id == idea_id)
            .where(Embedding.model == model, Embedding.part.in_(list(parts)),
                   or_(Embedding.idea_history_id.is_(None), _history_matchable(location_ids, time)),
                   idea_in_scope(location_ids, time), true() if narrowed is None else narrowed)
            .group_by(Idea.id)
            .order_by(similarity.desc(), Idea.id))


def first_start(location_ids: Collection[int]) -> ColumnElement:
    """`location_ids` の場所で効く履歴の行のうち、一番早い始まり。始まりの空いた行は数えない。"""
    row = aliased(IdeaHistory)
    return (select(func.min(row.start))
            .where(row.idea_id == Idea.id, _placed(row, location_ids), row.start.is_not(None))
            .correlate(Idea)
            .scalar_subquery())


def later_ideas_select(location_ids: Collection[int], time: Stamp) -> Select:
    """`time` より後に始まる、`location_ids` の場所で効くアイデア。"""
    started = first_start(location_ids)
    return (select(Idea)
            .where(started > time)
            .order_by(started, Idea.id))
