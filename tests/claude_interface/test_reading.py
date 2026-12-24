"""名前の読み(`reading`)。人物役・本文の材料に渡ることと、本文のルビになること。"""
from data_access_logic.character.form import CharacterUpdateForm
from data_access_logic.character.read_knowledge import ReadKnowledge
from data_access_logic.character.update_character import UpdateCharacter
from data_access_logic.episode.form import EpisodeReviseForm
from data_access_logic.episode.read_episode_brief import ReadEpisodeBrief
from data_access_logic.episode.read_rubied_text import ReadRubiedText
from data_access_logic.episode.revise_episode import ReviseEpisode
from data_access_logic.episode_session.read_stage import ReadStage
from data_access_logic.idea.commit_idea import CommitIdea
from data_access_logic.idea.form import IdeaCreateForm, IdeaUpdateForm
from data_access_logic.idea.record import IdeaHistoryRow
from data_access_logic.idea.update_idea import UpdateIdea
from data_access_logic.knowers import KnowerRow
from data_access_logic.location.form import LocationUpdateForm
from data_access_logic.location.update_location import UpdateLocation
from data_access_logic.social_group.commit_social_group import CommitSocialGroup
from data_access_logic.social_group.commit_social_group_member import CommitSocialGroupMember
from data_access_logic.social_group.form import SocialGroupCreateForm, SocialGroupMemberCreateForm
from tool.ime_dictionary import collect_terms


def _idea(shown, world, called: str, reading: str | None = "えいどう"):
    """本質の名前が「影堂」で、太郎が `called` の名で知っているアイデア。"""
    return shown(CommitIdea(IdeaCreateForm(
        name="影堂", reading=reading, kind="組織", story_id=world.story_id,
        histories=[IdeaHistoryRow(start="1150/01/01", name=called, detail="裏通りの元締め",
                                  knowers=[KnowerRow(knower_id=world.character_ids[0], start="1180/01/01")])])))


def _known(shown, world) -> dict:
    return shown(ReadKnowledge(character_id=world.character_ids[0], time="1200/04/01"))


def test_reading_is_written_and_cleared(shown, world):
    idea = _idea(shown, world, "影堂")
    assert idea["reading"] == "えいどう"

    kept = shown(UpdateIdea(IdeaUpdateForm(id=idea["id"], kind="群れ")))
    assert kept["reading"] == "えいどう"

    cleared = shown(UpdateIdea(IdeaUpdateForm(id=idea["id"], reading=None)))
    assert cleared["reading"] is None


def test_character_role_gets_readings(shown, world):
    taro, hanako = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(id=taro, reading="たろう")))
    shown(UpdateCharacter(CharacterUpdateForm(id=hanako, reading="はなこ")))
    group = shown(CommitSocialGroup(SocialGroupCreateForm(name="影堂", reading="えいどう", kind="組", text="裏の稼ぎ")))
    shown(CommitSocialGroupMember(SocialGroupMemberCreateForm(
        social_group_id=group["id"], character_id=taro, start="1180/01/01")))

    knowledge = _known(shown, world)

    assert knowledge["自分"]["読み"] == "たろう"
    assert [row["誰への読み"] for row in knowledge["関係"] if row["誰へ"] == "テスト花子"] == ["はなこ"]
    assert [person["読み"] for person in knowledge["知っている人物"] if person["名前"] == "テスト花子"] == ["はなこ"]
    assert [row["読み"] for row in knowledge["属する群れ"] if row["名前"] == "影堂"] == ["えいどう"]


def test_names_without_reading_have_no_heading(shown, world):
    knowledge = _known(shown, world)

    assert "読み" not in knowledge["自分"]
    assert all("誰への読み" not in row for row in knowledge["関係"])


def test_idea_reading_goes_with_its_own_name_only(shown, world):
    """読みは本質の名前のもの。人物が別の呼び名で知っているなら、本質の名前の読みは明かさない。"""
    from data_access_logic.character.read_known_ideas import ReadKnownIdeas

    def called(word: str) -> list[dict]:
        [found] = shown(ReadKnownIdeas(character_id=world.character_ids[0], time="1200/04/01", words=[word]))
        return [name for idea in found["知っているアイデア"] for name in idea["知っている呼び名"]
                if name["呼び名"] == word]

    _idea(shown, world, "影堂")
    _idea(shown, world, "波止場の衆")

    assert "えいどう" in [name.get("読み") for name in called("影堂")]
    assert [name.get("読み") for name in called("波止場の衆")] == [None]


def test_writer_and_narrator_get_readings(shown, world):
    shown(UpdateCharacter(CharacterUpdateForm(id=world.character_ids[0], reading="たろう")))
    shown(UpdateLocation(LocationUpdateForm(id=world.location_id, reading="テストのみやこ")))

    brief = shown(ReadEpisodeBrief(episode_id=world.episode_id))
    episode = brief["この話"]
    stage = shown(ReadStage(episode_id=world.episode_id))

    assert [member["読み"] for member in episode["登場人物"] if member["名前"] == "テスト太郎"] == ["たろう"]
    assert "テストのみやこ" in [place.get("読み") for place in episode["場所(広い順)"]]
    assert "「読み」" in brief["材料の読み方"]
    assert [member["読み"] for member in stage["登場人物"] if member["名前"] == "テスト太郎"] == ["たろう"]


def test_rubied_text_is_returned_without_writing(shown, world):
    _idea(shown, world, "影堂")
    shown(ReviseEpisode(EpisodeReviseForm(id=world.episode_id, main_text="影堂が来た。影堂は黙った。")))

    result = shown(ReadRubiedText(world.episode_id))
    assert result["text"] == "｜影堂《えいどう》が来た。影堂は黙った。"
    assert result["added"] == [{"name": "影堂", "reading": "えいどう"}]

    draft = shown(ReadRubiedText(world.episode_id, text="書きかけの影堂。"))
    assert draft["text"] == "書きかけの｜影堂《えいどう》。"

    # 書いてはいない。確定すると、字数にルビは入らない
    assert shown(ReadRubiedText(world.episode_id))["added"] != []
    saved = shown(ReviseEpisode(EpisodeReviseForm(id=world.episode_id, main_text=result["text"])))
    assert saved["main_text"] == result["text"]
    assert saved["letters"] == len("影堂が来た。影堂は黙った。")


def test_readings_of_another_story_are_not_used(shown, world):
    from data_access_logic.story.commit_story import CommitStory
    from data_access_logic.story.form import StoryCreateForm

    other = shown(CommitStory(StoryCreateForm(name="別の作品", text="別の世界")))
    shown(CommitIdea(IdeaCreateForm(name="異界門", reading="いかいもん", kind="施設", story_id=other["id"])))

    assert shown(ReadRubiedText(world.episode_id, text="異界門が開く。"))["added"] == []


def test_ime_dictionary_takes_the_reading(shown, world):
    shown(CommitIdea(IdeaCreateForm(name="辞書試験語", reading="ジショシケンゴ", kind="概念", story_id=world.story_id)))

    assert [term.reading for term in collect_terms() if term.word == "辞書試験語"] == ["ジショシケンゴ"]
