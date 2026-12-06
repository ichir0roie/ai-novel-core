"""プロット(`data_access_logic/plot/`)の入口と、話とプロットの一対一の結び。"""
import pytest

from data_access_logic.episode.cast_episode import CastEpisode
from data_access_logic.episode.commit_episode import CommitEpisode
from data_access_logic.episode.form import EpisodeCommitForm
from data_access_logic.plot.commit_plot import CommitPlot
from data_access_logic.plot.delete_plot import DeletePlot
from data_access_logic.plot.form import PlotForm
from data_access_logic.plot.read_plots import ReadPlots
from db.schema import Episode, Plot, get_env_session


def test_world_plot_without_episode(shown, world):
    taro, hanako = world.character_ids
    parent = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの戦の流れ", text="北で戦が起きる",
                                       start="1200/05/01", end="1200/06/30")))
    child = shown(CommitPlot(PlotForm(
        story_id=world.story_id, name="テストの出陣", text="太郎が北へ発つ", start="1200/05/10", parent_plot_id=parent["id"],
        location_id=world.location_id, character_ids=[taro], mentioned_character_ids=[hanako])))

    assert child["episode_id"] is None and child["parent_plot_id"] == parent["id"]
    assert (child["character_ids"], child["mentioned_character_ids"]) == ([taro], [hanako])

    plots = {plot["id"]: plot for plot in shown(ReadPlots(story_id=world.story_id, since="1200/05", until="1200/05"))}
    assert {parent["id"], child["id"]} <= set(plots)

    with pytest.raises(ValueError, match="子のプロット"):
        DeletePlot(parent["id"]).result()
    shown(DeletePlot(child["id"]))
    shown(DeletePlot(parent["id"]))


def test_episode_writes_go_to_its_plot(shown, world):
    taro, hanako = world.character_ids
    episode = shown(CommitEpisode(EpisodeCommitForm(story_id=world.story_id, title="テストの枠", start="1200/07/01 10:00:00")))
    # プロットを渡さなければ、話のプロットは足さない
    assert episode["plot_id"] is None

    episode = shown(CommitEpisode(EpisodeCommitForm(id=episode["id"], plot_text="港で別れる", location_id=world.location_id)))
    shown(CastEpisode(episode_id=episode["id"], character_ids=[taro], mentioned_character_ids=[hanako]))

    with get_env_session() as s:
        row = s.get_one(Episode, episode["id"])
        plot = s.get_one(Plot, row.plot_id)
        # プロットは話の題・時刻で足し、文・場所は話の入口から書く
        assert (plot.name, plot.text, plot.location_id) == ("テストの枠", "港で別れる", world.location_id)
        assert str(plot.start) == "1200/07/01 10:00:00"
    result = shown(CommitEpisode(EpisodeCommitForm(id=episode["id"], title="題だけ直す")))
    assert (result["plot_text"], result["location_id"]) == ("港で別れる", world.location_id)
    assert (result["character_ids"], result["mentioned_character_ids"]) == ([taro], [hanako])
