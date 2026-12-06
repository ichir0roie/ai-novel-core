"""プロット(`data_access_logic/plot/`)の入口と、話とプロットの結び(話はプロットから作り、一つのプロットに話がいくつか付くこともある)。"""
import pytest
from sqlalchemy import select

from data_access_logic.episode.cast_episode import CastEpisode
from data_access_logic.episode.commit_episode import CommitEpisode
from data_access_logic.episode.delete_episode import DeleteEpisode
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

    assert child["episode_ids"] == [] and child["parent_plot_id"] == parent["id"]
    assert (child["character_ids"], child["mentioned_character_ids"]) == ([taro], [hanako])

    plots = {plot["id"]: plot for plot in shown(ReadPlots(story_id=world.story_id, since="1200/05", until="1200/05"))}
    assert {parent["id"], child["id"]} <= set(plots)

    with pytest.raises(ValueError, match="子のプロット"):
        DeletePlot(parent["id"]).result()
    shown(DeletePlot(child["id"]))
    shown(DeletePlot(parent["id"]))


def test_episode_is_created_from_a_plot(shown, world):
    plot = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの枠", start="1200/07/01 10:00:00",
                                     end="1200/07/01 12:00:00")))
    episode = shown(CommitEpisode(EpisodeCommitForm(plot_id=plot["id"])))

    # 作品・題・時刻はプロットのものを写す
    assert episode["plot_id"] == plot["id"] and episode["story_id"] == world.story_id
    assert (episode["title"], episode["start"], episode["end"]) == ("テストの枠", "1200/07/01 10:00:00", "1200/07/01 12:00:00")
    # 一つのプロットに話をもう一つ作れ、題・時刻を共にする
    second = shown(CommitEpisode(EpisodeCommitForm(plot_id=plot["id"])))
    assert (second["title"], second["start"]) == (episode["title"], episode["start"])
    listed = shown(ReadPlots(story_id=world.story_id, since="1200/07/01", until="1200/07/01"))
    assert [one["episode_ids"] for one in listed if one["id"] == plot["id"]] == [[episode["id"], second["id"]]]
    # プロットの無い話は作れない
    with pytest.raises(ValueError, match="plot_id は必須"):
        EpisodeCommitForm(story_id=world.story_id, title="プロットの無い話")
    with pytest.raises(ValueError, match="付け替えない"):
        EpisodeCommitForm(id=episode["id"], plot_id=plot["id"])
    # 話の付いたプロットは消せず、話を消せばプロットは話の付かないプロットとして残る
    with pytest.raises(ValueError, match="話 id="):
        DeletePlot(plot["id"]).result()
    shown(DeleteEpisode(episode["id"]))
    shown(DeleteEpisode(second["id"]))
    with get_env_session() as s:
        assert s.get(Plot, plot["id"]) is not None
    shown(DeletePlot(plot["id"]))


def test_episode_writes_go_to_its_plot(shown, world):
    taro, hanako = world.character_ids
    plot = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの枠", start="1200/07/01 10:00:00")))
    episode = shown(CommitEpisode(EpisodeCommitForm(plot_id=plot["id"])))

    episode = shown(CommitEpisode(EpisodeCommitForm(id=episode["id"], plot_text="港で別れる", location_id=world.location_id)))
    shown(CastEpisode(episode_id=episode["id"], character_ids=[taro], mentioned_character_ids=[hanako]))

    with get_env_session() as s:
        row = s.get_one(Episode, episode["id"])
        stored = s.get_one(Plot, row.plot_id)
        # 文・場所は話の入口から、話のプロットに書く
        assert (stored.id, stored.text, stored.location_id) == (plot["id"], "港で別れる", world.location_id)
    result = shown(CommitEpisode(EpisodeCommitForm(id=episode["id"], title="題だけ直す")))
    assert (result["plot_text"], result["location_id"]) == ("港で別れる", world.location_id)
    assert (result["character_ids"], result["mentioned_character_ids"]) == ([taro], [hanako])


def test_episode_title_and_times_live_on_its_plot(shown, world):
    from gui.api.overview import overview

    plot = shown(CommitPlot(PlotForm(story_id=world.story_id, name="テストの見取り図の筋", start="1200/04/01 08:00:00",
                                     end="1200/04/01 10:00:00")))
    episode = shown(CommitEpisode(EpisodeCommitForm(plot_id=plot["id"])))
    # 話の題・時刻を直すと、話のプロットの名前・時刻が変わる
    shown(CommitEpisode(EpisodeCommitForm(id=episode["id"], title="直した題", start="1200/04/01 12:00:00",
                                          end="1200/04/01 14:00:00")))

    with get_env_session() as s:
        stored = s.get_one(Plot, plot["id"])
        assert (stored.name, str(stored.start), str(stored.end)) == ("直した題", "1200/04/01 12:00:00", "1200/04/01 14:00:00")
        # 話の時刻で並べる・絞る問い合わせは、プロットの時刻を引く
        assert s.scalar(select(Episode.id).where(Episode.start == stored.start, Episode.id == episode["id"])) == episode["id"]
        result = overview(s, world.story_id)

    [placed] = [one for one in result.plots if one.id == plot["id"]]
    assert (placed.start, placed.name, placed.episode_ids) == ("1200/04/01 12:00:00", "直した題", [episode["id"]])
    [shown_episode] = [one for one in result.episodes if one.id == episode["id"]]
    assert (shown_episode.start, shown_episode.title, shown_episode.plot_id) == ("1200/04/01 12:00:00", "直した題", plot["id"])
