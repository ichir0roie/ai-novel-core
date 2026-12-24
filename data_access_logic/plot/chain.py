#!/usr/bin/env python3
"""プロットの先祖。話を書くときは、話のプロットだけでなく、それを含む上位のプロット(いくつかの流れに属すこともある)まで
さかのぼって読む。"""
from __future__ import annotations

from sqlalchemy import Select, Subquery, func, literal, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.interfaces import ORMOption

from data_access_logic.entrypoint import UnknownRecordError
from db.schema import Plot, PlotLink

# 結ぶときに輪を作らせない(`plot.steps.check_parents`)が、読むときも際限なくたどらない
_DEPTH_LIMIT = 100


def ancestor_depths(plot_ids: list[int] | Select[tuple[int]]) -> Subquery:
    """`plot_ids` のプロットと、親をたどった先祖の id と、一番近い段(`plot_ids` が 0)の副問い合わせ。
    親がいくつもあって同じ先祖に別の道で着いても、一件にまとめる。"""
    chain = (select(Plot.id.label("id"), literal(0).label("depth"))
             .where(Plot.id.in_(plot_ids)).cte("plot_chain", recursive=True))
    chain = chain.union_all(
        select(PlotLink.parent_plot_id, chain.c.depth + 1)
        .where(PlotLink.child_plot_id == chain.c.id, chain.c.depth < _DEPTH_LIMIT))
    return select(chain.c.id, func.min(chain.c.depth).label("depth")).group_by(chain.c.id).subquery("plot_depth")


def plot_chain_depths(s: Session, plot_id: int, *options: ORMOption, with_self: bool = True) -> list[tuple[Plot, int]]:
    """`plot_id` のプロットと、親をたどった一番上までのプロットと、その段(`plot_id` が 0、親が 1)。
    近い順で、同じ段は早い順。親が何段・いくつあっても、一回の問い合わせで引く。`with_self` が偽なら先祖だけ。
    `options` のリレーションも読む。そのときだけ読み直す(`populate_existing`)ので、ほかで読んである行の関連は、
    `options` を渡さなければ消さない。"""
    depths = ancestor_depths([plot_id])
    query = select(Plot, depths.c.depth).join(depths, Plot.id == depths.c.id)
    if not with_self:
        query = query.where(depths.c.depth > 0)
    query = query.order_by(depths.c.depth, Plot.start.asc().nulls_last(), Plot.id)
    if options:
        query = query.options(*options).execution_options(populate_existing=True)
    found = [(plot, depth) for plot, depth in s.execute(query).unique().tuples()]
    if with_self and not found:
        raise UnknownRecordError(f"id={plot_id} の plot が見つからない")
    return found


def plot_chain(s: Session, plot_id: int, *options: ORMOption, with_self: bool = True) -> list[Plot]:
    """`plot_chain_depths` のプロットだけ。"""
    return [plot for plot, _ in plot_chain_depths(s, plot_id, *options, with_self=with_self)]


def descendant_ids(plot_id: int) -> Select[tuple[int]]:
    """`plot_id` のプロットの、子をたどった先のプロットの id(自分は含まない)。"""
    chain = (select(PlotLink.child_plot_id.label("id"), literal(1).label("depth"))
             .where(PlotLink.parent_plot_id == plot_id).cte("plot_descendants", recursive=True))
    chain = chain.union_all(
        select(PlotLink.child_plot_id, chain.c.depth + 1)
        .where(PlotLink.parent_plot_id == chain.c.id, chain.c.depth < _DEPTH_LIMIT))
    return select(chain.c.id)


def _parent_links(s: Session, plot_id: int) -> list[PlotLink]:
    return list(s.scalars(select(PlotLink).where(PlotLink.child_plot_id == plot_id)).all())


def add_parents(s: Session, plot_id: int, parent_ids: list[int]) -> None:
    """親のプロットを足す。もう結んである親は何もしない。輪になるかは書いたあとに `check_parents` で確かめる。"""
    linked = {link.parent_plot_id for link in _parent_links(s, plot_id)}
    s.add_all([PlotLink(parent_plot_id=parent_id, child_plot_id=plot_id)
               for parent_id in dict.fromkeys(parent_ids) if parent_id not in linked])
    s.flush()


def remove_parents(s: Session, plot_id: int, parent_ids: list[int]) -> None:
    """親のプロットから外す。結んでいない親は飛ばす。"""
    for link in _parent_links(s, plot_id):
        if link.parent_plot_id in parent_ids:
            s.delete(link)
    s.flush()


def set_parents(s: Session, plot_id: int, parent_ids: list[int]) -> None:
    """親のプロットを置き換える。残る親の結びには触れない。"""
    remove_parents(s, plot_id, [link.parent_plot_id for link in _parent_links(s, plot_id)
                                if link.parent_plot_id not in parent_ids])
    add_parents(s, plot_id, parent_ids)


def check_parents(s: Session, plot_id: int) -> None:
    """親をたどって自分に戻らないか(結んだ親で輪ができていないか)。"""
    depths = ancestor_depths(select(PlotLink.parent_plot_id).where(PlotLink.child_plot_id == plot_id))
    if s.scalar(select(depths.c.id).where(depths.c.id == plot_id)) is not None:
        raise ValueError(f"plot_id={plot_id} の親をたどると自分に戻る(輪になる)")
