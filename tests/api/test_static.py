"""固定の一覧(`gui/api/interface.py`)と、画面が持つ書き出したもの(`gui/api/dump_static.py`)が、コードとずれていないか。"""
from pathlib import Path

from gui.api import catalog, dump_static, interface


def test_entrance_lists_match_code():
    classes = catalog.entrance_classes()

    assert interface.DB_ENTRANCES == {id_ for id_, cls in classes.items() if not catalog.uses_claude(cls)}
    assert interface.CLAUDE_ENTRANCES == {id_ for id_, cls in classes.items() if catalog.uses_claude(cls)}
    for id_, cls in classes.items():
        assert interface.entrance_class(id_) is cls


def test_dumped_files_are_current():
    # ずれていたら `.venv/bin/python -m gui.api.dump_static` と `(cd gui/web && npm run types)` を回す
    for path, text in dump_static.files().items():
        with open(path, encoding="utf-8") as f:
            assert f.read() == text, path


def test_tables():
    tables = {table["name"]: table for table in dump_static.tables()["tables"]}

    assert set(tables) == {"story", "episode", "plot", "foreshadowing", "character", "character_relation", "character_skill", "character_motivation", "event", "location", "idea",
                           "meme", "oracle", "style_preference", "custom_stamp",
                           "social_group", "social_group_member", "social_group_norm", "social_group_tie", "social_group_view"}
    assert {child["name"] for child in tables["character"]["child_lists"]} == {
        "parameters", "locations", "routines", "histories"}


def test_entrances():
    entrances = {entrance["id"]: entrance for entrance in dump_static.entrances()["entrances"]}

    start_story = entrances["story.start_story.StartStory"]
    assert start_story["writes"] is False
    assert [param["name"] for param in start_story["params"]] == [
        "story_id", "time", "episodes", "count", "reach", "levels"]
    assert entrances["episode.delete_episode.DeleteEpisode"]["writes"] is True
    # claude を叩く入口は出さない
    assert "event.commit_event.CommitEvent" not in entrances


def test_readme_lists_every_entrance():
    # 入口があるのに「無い」と見落とさないよう、readme の「行ごとの入口」に全部の入口を載せておく
    readme = Path(__file__).resolve().parents[2] / "data_access_logic" / "readme.md"
    section = readme.read_text(encoding="utf-8").split("## 行ごとの入口", 1)[1].split("\n## ", 1)[0]
    missing = sorted(id_ for id_ in interface.DB_ENTRANCES | interface.CLAUDE_ENTRANCES
                     if f"`{id_.rsplit('.', 1)[1]}`" not in section)
    assert missing == []
