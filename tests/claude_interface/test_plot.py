"""プロット(`data_access_logic/plot/`)の入口と、話とプロットの結び(話はプロットから作り、話とプロットは一対一。話の口はプロットを書かない)。"""
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from data_access_logic.episode.commit_episode import CommitEpisode
from data_access_logic.episode.delete_episode import DeleteEpisode
from data_access_logic.episode.form import EpisodeCommitForm
from data_access_logic.episode.read_episode_brief import ReadEpisodeBrief
from data_access_logic.plot.chain import plot_chain
from data_access_logic.plot.commit_plot import CommitPlot
from data_access_logic.plot.delete_plot import DeletePlot
from data_access_logic.plot.form import PlotForm
from data_access_logic.plot.read_plot_text_history import ReadPlotTextHistory
from data_access_logic.plot.read_plots import ReadPlots
from db.schema import Episode, Plot, PlotTextHistory, get_env_session
from db.writer import writing


def test_world_plot_without_episode(shown, world):
    taro, hanako = world.character_ids
    parent = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの戦の流れ", text="北で戦が起きる",
                                       start="1200/05/01", end="1200/06/30")))
    child = shown(CommitPlot(PlotForm(
        story_id=world.story_id, name="テストの出陣", text="太郎が北へ発つ", start="1200/05/10", parent_plot_ids=[parent["id"]],
        location_id=world.location_id, character_ids=[taro], mentioned_character_ids=[hanako])))

    assert child["episode_id"] is None and child["parent_plot_ids"] == [parent["id"]]
    assert (child["character_ids"], child["mentioned_character_ids"]) == ([taro], [hanako])

    plots = {plot["id"]: plot for plot in shown(ReadPlots(story_id=world.story_id, since="1200/05", until="1200/05"))}
    assert {parent["id"], child["id"]} <= set(plots)

    with pytest.raises(ValueError, match="子のプロット"):
        DeletePlot(parent["id"]).result()
    shown(DeletePlot(child["id"]))
    shown(DeletePlot(parent["id"]))


def test_plot_with_several_parents(shown, world):
    def plot(name: str, start: str, parent_ids: list[int] | None = None) -> int:
        return shown(CommitPlot(PlotForm(story_id=world.story_id, name=name, start=start, parent_plot_ids=parent_ids)))["id"]

    top = plot("テストの一年", "1200/01/01")
    war = plot("テストの戦", "1200/04/01", [top])
    love = plot("テストの恋", "1200/03/01")
    scene = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの別れ", start="1200/05/01",
                                      parent_plot_ids=[war, love])))
    assert scene["parent_plot_ids"] == [war, love]

    # 近い順で、同じ段は早い順。親がいくつあっても一件ずつ
    with get_env_session() as s:
        assert [row.id for row in plot_chain(s, scene["id"])] == [scene["id"], love, war, top]
    # 親をたどって自分に戻る結びは止まる
    with pytest.raises(ValueError, match="輪"):
        CommitPlot(PlotForm(id=top, parent_plot_ids=[scene["id"]])).result()
    with pytest.raises(ValueError, match="子のプロット"):
        DeletePlot(war).result()

    # 話の材料には、話のプロットの先祖を始まりの早い順に渡す
    with get_env_session() as s:
        episode_plot_id = s.get_one(Episode, world.episode_id).plot_id
    shown(CommitPlot(PlotForm(id=episode_plot_id, parent_plot_ids=[scene["id"]])))
    brief = shown(ReadEpisodeBrief(episode_id=world.episode_id))
    assert [one["名前"] for one in brief["この話"]["上位のプロット(早い順)"]] == ["テストの一年", "テストの恋", "テストの戦", "テストの別れ"]

    shown(CommitPlot(PlotForm(id=episode_plot_id, parent_plot_ids=[])))
    shown(CommitPlot(PlotForm(id=scene["id"], parent_plot_ids=[love])))
    for plot_id in (war, scene["id"], love, top):
        shown(DeletePlot(plot_id))


def test_episode_is_created_from_a_plot(shown, world):
    plot = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの枠", start="1200/07/01 10:00:00",
                                     end="1200/07/01 12:00:00")))
    episode = shown(CommitEpisode(EpisodeCommitForm(plot_id=plot["id"])))

    # 作品・題・時刻はプロットのものを写す
    assert episode["plot_id"] == plot["id"] and episode["story_id"] == world.story_id
    assert (episode["title"], episode["start"], episode["end"]) == ("テストの枠", "1200/07/01 10:00:00", "1200/07/01 12:00:00")
    # 話とプロットは一対一なので、話の付いたプロットからはもう作れない
    with pytest.raises(ValueError, match="一対一"):
        CommitEpisode(EpisodeCommitForm(plot_id=plot["id"])).result()
    listed = shown(ReadPlots(story_id=world.story_id, since="1200/07/01", until="1200/07/01"))
    assert [one["episode_id"] for one in listed if one["id"] == plot["id"]] == [episode["id"]]
    # プロットの無い話は作れない
    with pytest.raises(ValueError, match="plot_id は必須"):
        EpisodeCommitForm(main_text="プロットの無い話")
    with pytest.raises(ValueError, match="付け替えない"):
        EpisodeCommitForm(id=episode["id"], plot_id=plot["id"])
    # 話の付いたプロットは消せず、話を消せばプロットは話の付かないプロットとして残る
    with pytest.raises(ValueError, match="話 id="):
        DeletePlot(plot["id"]).result()
    shown(DeleteEpisode(episode["id"]))
    with get_env_session() as s:
        assert s.get(Plot, plot["id"]) is not None
    shown(DeletePlot(plot["id"]))


@pytest.mark.parametrize("field", [
    {"title": "題"}, {"plot_text": "港で別れる"}, {"start": "1200/07/01"}, {"end": "1200/07/02"}, {"story_id": 1},
    {"custom_stamp_id": 1}, {"location_id": 1}, {"character_ids": [1]},
])
def test_episode_entrance_does_not_write_its_plot(field):
    # 話の口はプロットの列を受けない(プロットはプロットの口で書く)
    with pytest.raises(ValidationError, match="Extra inputs"):
        EpisodeCommitForm(id=1, **field)


def test_episode_reads_what_its_plot_entrance_wrote(shown, world):
    taro, hanako = world.character_ids
    plot = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの枠", start="1200/07/01 10:00:00")))
    episode = shown(CommitEpisode(EpisodeCommitForm(plot_id=plot["id"], viewpoint_character_id=taro)))

    shown(CommitPlot(PlotForm(id=plot["id"], text="港で別れる", location_id=world.location_id, character_ids=[taro],
                              mentioned_character_ids=[hanako])))
    result = shown(CommitEpisode(EpisodeCommitForm(id=episode["id"], main_text="港で別れた。")))
    assert (result["plot_text"], result["location_id"], result["viewpoint_character_id"]) == (
        "港で別れる", world.location_id, taro)
    assert (result["character_ids"], result["mentioned_character_ids"]) == ([taro], [hanako])


def test_episode_title_and_times_live_on_its_plot(shown, world):
    from gui.api.overview import overview

    plot = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの見取り図の筋", start="1200/04/01 08:00:00",
                                     end="1200/04/01 10:00:00")))
    episode = shown(CommitEpisode(EpisodeCommitForm(plot_id=plot["id"])))
    # プロットの名前・時刻を直すと、話の題・時刻も変わる
    shown(CommitPlot(PlotForm(id=plot["id"], name="直した題", start="1200/04/01 12:00:00", end="1200/04/01 14:00:00")))

    with get_env_session() as s:
        stored = s.get_one(Plot, plot["id"])
        assert (stored.name, str(stored.start), str(stored.end)) == ("直した題", "1200/04/01 12:00:00", "1200/04/01 14:00:00")
        # 話の時刻で並べる・絞る問い合わせは、プロットの時刻を引く
        assert s.scalar(select(Episode.id).where(Episode.start == stored.start, Episode.id == episode["id"])) == episode["id"]
        result = overview(s, world.story_id)

    [placed] = [one for one in result.plots if one.id == plot["id"]]
    assert (placed.start, placed.name, placed.episode_id) == ("1200/04/01 12:00:00", "直した題", episode["id"])
    [shown_episode] = [one for one in result.episodes if one.id == episode["id"]]
    assert (shown_episode.start, shown_episode.title, shown_episode.plot_id) == ("1200/04/01 12:00:00", "直した題", plot["id"])


def _plot_text_history(plot_id: int) -> list[str]:
    with get_env_session() as s:
        return list(s.scalars(select(PlotTextHistory.text)
                              .where(PlotTextHistory.plot_id == plot_id).order_by(PlotTextHistory.id)))


def test_plot_text_history_keeps_replaced_text(shown, world):
    plot = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの整理", text="作者のメモ")))
    # 入口(GUI の保存もこの入口)・ORM の直接の書き換えのどれでも、直す前の文が残る
    CommitPlot(PlotForm(id=plot["id"], text="整理した文")).run()
    with get_env_session() as s:
        s.get_one(Plot, plot["id"]).text = "画面で直した文"
        s.commit()
    # 文を変えない保存と、同じ文の入れ直しは残さない
    CommitPlot(PlotForm(id=plot["id"], name="題だけ直す")).run()
    CommitPlot(PlotForm(id=plot["id"], text="画面で直した文")).run()
    assert _plot_text_history(plot["id"]) == ["作者のメモ", "整理した文"]

    history = shown(ReadPlotTextHistory(plot["id"]))
    assert [version["text"] for version in history] == ["整理した文", "作者のメモ"]
    assert len(shown(ReadPlotTextHistory(plot["id"], version_count=1))) == 1

    # 文の無いプロットに初めて書いたときは、残す文が無い
    empty = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの空の枠")))
    CommitPlot(PlotForm(id=empty["id"], text="初めて書いた")).run()
    assert _plot_text_history(empty["id"]) == []

    # プロットを消せば履歴も残さない
    shown(DeletePlot(plot["id"]))
    shown(DeletePlot(empty["id"]))
    assert _plot_text_history(plot["id"]) == []


def test_ai_writer_keeps_history_of_its_own_plot(world):
    # 作者モードの AI が自分のプロットを直しても、履歴の行は守りに止められない
    with writing("ai"), get_env_session() as s, s.begin():
        plot = Plot(story_id=world.story_id, name="テストの AI のプロット", text="AI の筋")
        s.add(plot)
        s.flush()
        plot_id = plot.id
    with writing("ai"), get_env_session() as s, s.begin():
        s.get_one(Plot, plot_id).text = "AI が直した筋"
    assert _plot_text_history(plot_id) == ["AI の筋"]
    with writing("ai"), get_env_session() as s, s.begin():
        s.delete(s.get_one(Plot, plot_id))
