"""書き手(`db/writer.py`)から入る行の出自(`db/origin.py`)。出自は記録だけで、書き込みは止めない。"""
from sqlalchemy import delete, select

from db.schema import Character, CharacterHistory, CharacterLocation, Episode, Meme, Plot, Story, get_env_session
from db.stamp import Stamp
from db.writer import generated, writing


def _ai_meme(text: str) -> int:
    with writing("ai"), get_env_session() as s, s.begin():
        meme = Meme(text=text)
        s.add(meme)
        s.flush()
        return meme.id


def test_new_rows_take_the_writer_as_origin(world):
    meme_id = _ai_meme("AI のミーム")
    with get_env_session() as s:
        assert s.get_one(Meme, meme_id).origin == "ai"
        assert s.get_one(Meme, world.meme_id).origin == "user"


def test_rows_added_in_generated_flows_are_ai():
    with generated(), get_env_session() as s, s.begin():
        meme = Meme(text="生成で足したミーム")
        s.add(meme)
        s.flush()
        assert meme.origin == "ai"


def test_ai_may_change_and_delete_user_rows(world):
    character_id = world.character_ids[0]
    with writing("ai"), get_env_session() as s, s.begin():
        s.get_one(Character, character_id).text = "AI が書き換えた"
    with get_env_session() as s:
        character = s.get_one(Character, character_id)
        assert (character.text, character.origin) == ("AI が書き換えた", "user")
    meme_id = _ai_meme("作者の行にするミーム")
    with get_env_session() as s, s.begin():
        s.get_one(Meme, meme_id).text = "作者が直した"
    with writing("ai"), get_env_session() as s, s.begin():
        s.execute(delete(Meme).where(Meme.id == meme_id))
    with get_env_session() as s:
        assert s.get(Meme, meme_id) is None


def test_ai_may_write_stories_and_plots(world):
    with writing("ai"), get_env_session() as s, s.begin():
        story = Story(name="AI の作品", text="筋")
        s.add(story)
        s.flush()
        assert story.origin == "ai"
        plot = s.get_one(Episode, world.episode_id).plot
        assert plot is not None
        plot.text = "AI が書いたプロット"
    with get_env_session() as s:
        plot = s.get_one(Episode, world.episode_id).plot
        assert plot is not None and plot.text == "AI が書いたプロット"


def test_character_mode_may_change_rows(world):
    character_id = world.character_ids[0]
    with writing("ai_append"), get_env_session() as s, s.begin():
        s.add(Plot(story_id=world.story_id, name="人物の筋", text="人物モードが足した"))
        location = s.get_one(CharacterLocation, world.character_location_id)
        location.end = None
        s.get_one(Character, character_id).text = "人物モードが書き換えた"
    with get_env_session() as s:
        assert s.get_one(Character, character_id).text == "人物モードが書き換えた"


def test_ai_children_of_user_rows_are_ai(world):
    character_id = world.character_ids[0]
    with writing("ai"), get_env_session() as s, s.begin():
        character = s.get_one(Character, character_id)
        character.histories = [*character.histories,
                                CharacterHistory(start=Stamp.parse("1200"), description="AI が足した来歴")]
    with get_env_session() as s:
        added = s.scalars(select(CharacterHistory).where(
            CharacterHistory.character_id == character_id, CharacterHistory.description == "AI が足した来歴")).one()
        assert added.origin == "ai"


def test_user_edit_makes_ai_row_the_users():
    meme_id = _ai_meme("作者が直すミーム")
    with generated(), get_env_session() as s, s.begin():
        s.get_one(Meme, meme_id).category = "信条"
    with get_env_session() as s:
        assert s.get_one(Meme, meme_id).origin == "ai"
    with get_env_session() as s, s.begin():
        s.get_one(Meme, meme_id).text = "作者が直した"
    with get_env_session() as s:
        assert s.get_one(Meme, meme_id).origin == "user"


def test_origin_is_not_taken_from_input(world):
    with get_env_session() as s, s.begin():
        s.get_one(Meme, world.meme_id).origin = "ai"
    with get_env_session() as s:
        assert s.get_one(Meme, world.meme_id).origin == "user"
