"""話と出来事の結び(`episode_event`)の入口。"""
from sqlalchemy import select

from data_access_logic.episode.form import EpisodeEventLinkForm
from data_access_logic.episode.link_episode_events import LinkEpisodeEvents
from data_access_logic.episode.read_episode_brief import ReadEpisodeBrief
from data_access_logic.episode.read_episode_events import ReadEpisodeEvents
from data_access_logic.episode.unlink_episode_events import UnlinkEpisodeEvents
from data_access_logic.event.delete_event import DeleteEvent
from db.schema import Episode, EpisodeEvent, EpisodeEventUse, get_env_session
from gui.api.overview import overview


def _uses(result) -> dict[int, str]:
    return {link["event"]["id"]: link["use"] for link in result}


def test_link_reads_both_ways_and_updates_use(shown, world):
    linked = shown(LinkEpisodeEvents(world.episode_id, [
        EpisodeEventLinkForm(event_id=world.event_id),
        EpisodeEventLinkForm(event_id=world.child_event_id, use=EpisodeEventUse.ADOPTED)]))
    assert _uses(linked) == {world.event_id: "前提", world.child_event_id: "取り込み"}

    # 結んである出来事は使い方だけを直し、行を増やさない
    relinked = shown(LinkEpisodeEvents(world.episode_id, [
        EpisodeEventLinkForm(event_id=world.event_id, use=EpisodeEventUse.CONFLICT)]))
    assert _uses(relinked) == {world.event_id: "食い違い", world.child_event_id: "取り込み"}

    by_event = shown(ReadEpisodeEvents(event_id=world.child_event_id))
    assert [link["episode"]["id"] for link in by_event] == [world.episode_id]

    remaining = shown(UnlinkEpisodeEvents(world.episode_id, [world.event_id]))
    assert _uses(remaining) == {world.child_event_id: "取り込み"}


def test_brief_carries_linked_events_with_text(shown, world):
    shown(LinkEpisodeEvents(world.episode_id, [
        EpisodeEventLinkForm(event_id=world.child_event_id, use=EpisodeEventUse.ADOPTED)]))

    brief = shown(ReadEpisodeBrief(episode_id=world.episode_id))

    [linked] = brief["この話に結んだ出来事"]
    assert (linked["出来事id"], linked["使い方"]) == (world.child_event_id, "取り込み")
    assert "本文" in linked


def test_deleting_event_drops_links(shown, world):
    shown(LinkEpisodeEvents(world.episode_id, [EpisodeEventLinkForm(event_id=world.child_event_id)]))

    shown(DeleteEvent(world.child_event_id))

    with get_env_session() as s:
        assert s.scalars(select(EpisodeEvent).where(EpisodeEvent.episode_id == world.episode_id)).all() == []


def test_overview_lists_linked_events(shown, world):
    shown(LinkEpisodeEvents(world.episode_id, [EpisodeEventLinkForm(event_id=world.child_event_id)]))

    with get_env_session() as s:
        result = overview(s, world.story_id)

    [episode] = [episode for episode in result.episodes if episode.id == world.episode_id]
    assert episode.event_ids == [world.child_event_id]


def test_overview_gives_letters_of_the_text(world):
    with get_env_session() as s:
        episode = s.get_one(Episode, world.episode_id)
        episode.main_text = "あいうえお"
        s.commit()
        written = overview(s, world.story_id)
        episode.main_text = ""
        s.commit()
        unwritten = overview(s, world.story_id)

    assert [one.letters for one in written.episodes if one.id == world.episode_id] == [5]
    assert [one.letters for one in unwritten.episodes if one.id == world.episode_id] == [0]
