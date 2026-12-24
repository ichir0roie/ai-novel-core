"""似たプロットを探す入口(`plot.search_similar_plots.SearchSimilarPlots`)。埋め込みは偽物(字の二字組が重なる文ほど近い)。"""
import uuid
from types import SimpleNamespace

import pytest

from data_access_logic import embedder
from data_access_logic.embedding.documents import EmbeddedTable
from data_access_logic.flows.embedding import refresh_embeddings
from db.schema import Embedding, Episode, Plot, PlotLink, Story, get_env_session
from gui.api import interface

ENTRANCE = "plot.search_similar_plots.SearchSimilarPlots"


def _call(args: dict) -> list[dict]:
    return interface.call(interface.entrance_class(ENTRANCE), args)


def _ids(found: list[dict]) -> list[int]:
    return [row["plot"]["id"] for row in found]


@pytest.fixture
def plots() -> SimpleNamespace:
    """一つの作品の木(作品と章)に、灯台の話二つ・親の筋・孫の場面・関わりの無い話・文の無いプロットと、別の作品の同じ話。"""
    mark = uuid.uuid4().hex[:6]
    lamp = "見習いが灯台の油を切らし、夜明け前に倉庫の油をこっそり足す"
    with get_env_session() as s:
        story, other = Story(name=f"似た筋の物語{mark}", text=""), Story(name=f"別の物語{mark}", text="")
        s.add_all([story, other])
        s.flush()
        chapter = Story(name=f"似た筋の章{mark}", text="", parent_story_id=story.id)
        s.add(chapter)
        s.flush()
        rows = {
            "lamp": Plot(name="灯台の夜", text=lamp, story_id=chapter.id),
            "greenhouse": Plot(name="温室の夜", text="見習いが温室の油を切らし、夜明け前に倉庫の油をこっそり足す", story_id=story.id),
            "bread": Plot(name="パンの朝", text="屋台でパンを焼いて売る", story_id=chapter.id),
            "flow": Plot(name="灯台の流れ", text=lamp, story_id=chapter.id),
            "scene": Plot(name="灯台の一場面", text=lamp, story_id=chapter.id),
            "detail": Plot(name="灯台の一場面の続き", text=lamp, story_id=chapter.id),
            "blank": Plot(name="灯台の夜", text="\n", story_id=chapter.id),
            "foreign": Plot(name="灯台の夜", text=lamp, story_id=other.id),
        }
        s.add_all(rows.values())
        s.flush()
        ids = {key: row.id for key, row in rows.items()}
        s.add_all([PlotLink(parent_plot_id=ids["flow"], child_plot_id=ids["lamp"]),
                   PlotLink(parent_plot_id=ids["lamp"], child_plot_id=ids["scene"]),
                   PlotLink(parent_plot_id=ids["scene"], child_plot_id=ids["detail"])])
        episode = Episode(plot_id=ids["greenhouse"], main_text="", letters=0)
        s.add(episode)
        s.commit()
        return SimpleNamespace(**ids, story_id=chapter.id, episode_id=episode.id)


def test_plot_finds_similar_plots_outside_its_own_line(plots):
    # 自分・先祖・子孫・別の作品・文の無いプロットは返さず、同じ作品の木のプロットを近い順に返す
    found = _call({"plot_id": plots.lamp})

    assert _ids(found) == [plots.greenhouse, plots.bread]
    assert found[0]["similarity"] > found[1]["similarity"]
    assert found[0]["plot"]["episode_id"] == plots.episode_id


def test_text_finds_plots_by_meaning(plots, mock_embedder):
    found = _call({"text": "灯台の油を切らした見習い", "story_id": plots.story_id, "limit": 1})

    assert len(found) == 1 and found[0]["plot"]["id"] in {plots.lamp, plots.flow, plots.scene, plots.detail}
    assert ("query", 1) in mock_embedder.calls


def test_search_follows_edits_of_the_plot(plots):
    _call({"plot_id": plots.lamp})
    with get_env_session() as s, s.begin():
        s.get_one(Plot, plots.bread).text = "見習いが灯台の油を切らし、夜明け前に倉庫の油をこっそり足す"
        s.get_one(Plot, plots.greenhouse).text = ""

    # 直した文で探し、文を消したプロットは前の埋め込みが残っていても返さない
    assert _ids(_call({"plot_id": plots.lamp})) == [plots.bread]


def test_refresh_embeds_only_the_given_table(plots, mock_embedder):
    refresh_embeddings(mock_embedder, EmbeddedTable.IDEA)
    with get_env_session() as s:
        assert s.query(Embedding).filter(Embedding.plot_id == plots.lamp).count() == 0
    refresh_embeddings(mock_embedder, EmbeddedTable.PLOT)
    with get_env_session() as s, s.begin():
        assert s.query(Embedding).filter(Embedding.plot_id == plots.lamp).count() == 1
        assert s.query(Embedding).filter(Embedding.plot_id == plots.blank).count() == 0
        s.delete(s.get_one(Plot, plots.foreign))
    with get_env_session() as s:
        assert s.query(Embedding).filter(Embedding.plot_id == plots.foreign).count() == 0


@pytest.mark.parametrize("args", [{}, {"text": " "}, {"text": "灯台", "plot_id": 1}])
def test_needs_exactly_one_of_text_and_plot(args):
    with pytest.raises(ValueError, match="どちらか一つ"):
        _call(args)


def test_search_without_embedder_stops(plots, monkeypatch):
    monkeypatch.setattr(embedder, "_default", lambda: None)
    with pytest.raises(ValueError, match="埋め込みが使えない"):
        _call({"plot_id": plots.lamp})


def test_plot_without_text_stops(plots):
    with pytest.raises(ValueError, match="文が無い"):
        _call({"plot_id": plots.blank})
