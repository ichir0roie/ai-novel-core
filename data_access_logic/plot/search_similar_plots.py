#!/usr/bin/env python3
"""似たプロットを探す入口。プロットを書く前に、同じ展開をもう書いていないかを確かめる。

    interface.call(interface.entrance_class("plot.search_similar_plots.SearchSimilarPlots"),
                   {"text": "見習いが灯台の油を切らし、夜明け前にこっそり足す", "story_id": 1})
    interface.call(interface.entrance_class("plot.search_similar_plots.SearchSimilarPlots"), {"plot_id": 1})

`text`(一文でも、書く前のプロットの下書きでもよい)か `plot_id`(もうあるプロット)のどちらか一つを渡す。意味の近い順に返す。
続きの話・同じ顔ぶれの話も近く出るので、`similarity` では重複と決めず、返った文を読んで決める。
作品が決まれば(`story_id` か、`plot_id` のプロットの作品)、その作品の木(一番上の作品と、その下の章・外伝)から探す。
`plot_id` のプロット自身と、その先祖・子孫(同じ筋を大きく・細かく書いたもの)は返さない。
問いのベクトル(`query_vectors`)は呼ぶ口が足す(`embedding/fill.py`)。
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic import constants
from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.idea.models import QueryVectors
from data_access_logic.plot.chain import ancestor_depths, descendant_ids
from data_access_logic.plot.record import PlotRecord, SimilarPlot
from data_access_logic.query import common_query, plot_query
from db import story_scope
from db.schema import Plot


class SearchSimilarPlots(SessionEntrypoint):
    # 問いのベクトルを作る元の文の引数(`embedding/fill.py`)
    QUERY_TEXT = "text"

    def __init__(self, text: str | None = None, plot_id: int | None = None, story_id: int | None = None,
                 limit: int = constants.SIMILAR_PLOT_COUNT, query_vectors: QueryVectors | None = None):
        if (plot_id is None) == (not (text or "").strip()):
            raise ValueError("text か plot_id のどちらか一つを渡す")
        self.text = text
        self.plot_id = plot_id
        self.story_id = story_id
        self.limit = limit
        self.query_vectors = query_vectors

    def execute(self, s: Session) -> list[SimilarPlot]:
        if self.query_vectors is None:
            raise ValueError("埋め込みが使えないので、似たプロットを探せない"
                             "(web のセッションでは curl でなく `web_session.flows.run` で呼ぶ。上限に当たったなら少し待って呼び直す。"
                             "ローカル版にこの検索は無いので、作品のプロットを読んで確かめる)")
        model = self.query_vectors.model
        story_id = self.story_id if self.story_id is not None else story_scope.current_story_id()
        story_ids = None if story_id is None else common_query.world_story_ids(s, story_id)
        if self.plot_id is None:
            query = plot_query.plots_by_vector_select(self.query_vectors.vectors[0], model, story_ids)
        else:
            if not common_query.get_row(s, Plot, self.plot_id).text.strip():
                raise ValueError(f"plot_id={self.plot_id} のプロットに文が無い")
            query = (plot_query.plots_by_vector_select(plot_query.plot_vector(self.plot_id, model), model, story_ids)
                     .where(Plot.id.not_in(select(ancestor_depths([self.plot_id]).c.id)),
                            Plot.id.not_in(descendant_ids(self.plot_id))))
        rows = s.execute(query.options(*PlotRecord.LOAD_OPTIONS).limit(self.limit)
                         .execution_options(populate_existing=True)).all()
        return [SimilarPlot(similarity=round(similarity, 3), plot=PlotRecord.model_validate(plot)) for plot, similarity in rows]
