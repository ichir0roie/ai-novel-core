"""章を機械的に見渡す入口(時系列の食い違い・言い回しの使いすぎ・伏線)と、EPUB。"""
import io
import zipfile
from xml.etree import ElementTree

import pytest

from data_access_logic.episode.epub import story_epub
from data_access_logic.episode.find_repeated_phrases import FindRepeatedPhrases
from data_access_logic.foreshadowing.commit_foreshadowing import CommitForeshadowing
from data_access_logic.foreshadowing.delete_foreshadowing import DeleteForeshadowing
from data_access_logic.foreshadowing.form import ForeshadowingCreateForm, ForeshadowingUpdateForm
from data_access_logic.foreshadowing.list_foreshadowings import ListForeshadowings
from data_access_logic.foreshadowing.update_foreshadowing import UpdateForeshadowing
from data_access_logic.world.check_timeline import CheckTimeline
from db.stamp import Stamp
from db.schema import Character, Episode, Plot, PlotCharacter, Story, get_env_session


@pytest.fixture
def story_id() -> int:
    with get_env_session() as s:
        story = Story(name="見渡しの章", text="")
        s.add(story)
        s.commit()
        return story.id


def _episode(story_id: int, name: str, start: str | None, end: str | None = None, text: str = "", cast: tuple[int, ...] = (),
             mentioned: tuple[int, ...] = ()) -> tuple[int, int]:
    """(プロットの id, 話の id)"""
    with get_env_session() as s:
        plot = Plot(name=name, story_id=story_id, custom_stamp_id=s.get_one(Story, story_id).custom_stamp_id, start=start, end=end, text="",
                    plot_characters=[*(PlotCharacter(character_id=id_) for id_ in cast),
                                     *(PlotCharacter(character_id=id_, mentioned=True) for id_ in mentioned)])
        s.add(plot)
        s.flush()
        episode = Episode(plot_id=plot.id, main_text=text)
        s.add(episode)
        s.commit()
        return plot.id, episode.id


def test_check_timeline(shown, world, story_id):
    first, second = world.character_ids[:2]
    with get_env_session() as s:
        s.get_one(Character, first).start = Stamp.parse("1180")
        s.get_one(Character, first).end = Stamp.parse("1250")
        s.get_one(Character, second).start = s.get_one(Character, second).end = None
        s.commit()
    unborn, _ = _episode(story_id, "生まれる前", "1100/01/01", cast=(first,))
    dead, _ = _episode(story_id, "没後", "1300/01/01", cast=(first, second))
    _episode(story_id, "没後に名前だけ", "1310/01/01", mentioned=(first,))
    long, _ = _episode(story_id, "長い話", "1200/01/01", "1200/01/10", cast=(first, second))
    inside, _ = _episode(story_id, "その中の話", "1200/01/05", cast=(second,))
    _episode(story_id, "続きの話", "1200/01/10", "1200/01/11", cast=(first, second))

    result = shown(CheckTimeline(story_id=story_id))

    assert [(row["character"]["id"], row["plot"]["id"]) for row in result["lifespan"]] == [(first, unborn), (first, dead)]
    assert [(row["first"]["id"], row["second"]["id"], [c["id"] for c in row["characters"]], row["same_location"])
            for row in result["overlaps"]] == [(long, inside, [second], False)]


def test_find_repeated_phrases(shown, story_id):
    for i in range(3):
        _episode(story_id, f"話{i}", f"1200/01/0{i + 1}", text=f"ゆっくり顔を上げた。\n「何度も肩をすくめるな」\n{'顔を上げて、' * i}空が見えた。")
    _episode(story_id, "出ない話", "1200/01/05", text="何も無い。")

    result = shown(FindRepeatedPhrases(story_id=story_id, min_episodes=3))

    assert result["episode_count"] == 4
    phrases = {phrase["phrase"]: phrase for phrase in result["phrases"]}
    assert (phrases["顔を上げ"]["count"], phrases["顔を上げ"]["episode_count"]) == (6, 3)
    assert [use["count"] for use in phrases["顔を上げ"]["uses"]] == [1, 2, 3]
    assert "顔を上げ" in phrases["顔を上げ"]["uses"][0]["excerpt"]
    # セリフは数えない
    assert not any("肩" in phrase for phrase in phrases)


def test_foreshadowing_state_follows_episode_texts(shown, story_id):
    planted, planted_episode = _episode(story_id, "張る話", "1200/01/01")
    payoff, payoff_episode = _episode(story_id, "回収する話", "1200/02/01")
    added = shown(CommitForeshadowing(ForeshadowingCreateForm(name="消えた指輪", story_id=story_id, text="指輪の跡だけ見せる", planted_plot_id=planted)))

    def state() -> str:
        rows = shown(ListForeshadowings(story_id=story_id))
        assert [row["id"] for row in rows] == [added["id"]]
        return rows[0]["state"]

    def write(episode_id: int) -> None:
        with get_env_session() as s:
            s.get_one(Episode, episode_id).main_text = "書いた"
            s.commit()

    assert state() == "unplanted"
    write(planted_episode)
    assert state() == "open"
    shown(UpdateForeshadowing(ForeshadowingUpdateForm(id=added["id"], payoff_plot_id=payoff)))
    assert state() == "planned"
    write(payoff_episode)
    assert state() == "paid_off"
    assert shown(ListForeshadowings(story_id=story_id, open_only=True)) == []
    assert shown(DeleteForeshadowing(added["id"]))["name"] == "消えた指輪"
    assert shown(ListForeshadowings(story_id=story_id)) == []


def test_story_epub(story_id):
    _episode(story_id, "二話 <続>", "1200/01/02", text="｜石橋《いしばし》へ & 帰る。\n\n「\x0bうん」")
    _episode(story_id, "一話", "1200/01/01", text="始まり。")
    _episode(story_id, "まだの話", "1200/01/03")
    with get_env_session() as s:
        archive = zipfile.ZipFile(io.BytesIO(story_epub(s, story_id)))

    assert (archive.namelist()[0], archive.infolist()[0].compress_type) == ("mimetype", zipfile.ZIP_STORED)
    for name in archive.namelist():
        if name.endswith((".xhtml", ".opf", ".xml")):
            ElementTree.fromstring(archive.read(name))
    nav = archive.read("OEBPS/nav.xhtml").decode()
    assert nav.index("一話") < nav.index("二話 &lt;続&gt;")
    assert "まだの話" not in nav
    pages = "".join(archive.read(name).decode() for name in archive.namelist() if name.startswith("OEBPS/ep"))
    assert "<ruby>石橋<rt>いしばし</rt></ruby>へ &amp; 帰る。" in pages


def test_story_epub_without_texts(story_id):
    with get_env_session() as s, pytest.raises(ValueError, match="本文のある話が無い"):
        story_epub(s, story_id)
