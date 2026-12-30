"""本文・来歴を知る相手、人物が知ることのできるデータ(`character/read_knowledge`)と見た目(`read_appearance`)、
話のセッション(`episode_session/`)。"""
import json
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import delete, select

from ai.claude_code import ai_client
from data_access_logic import constants
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.commit_character_motivation import CommitCharacterMotivation
from data_access_logic.character.commit_character_nuance import CommitCharacterNuance
from data_access_logic.character.commit_character_relation import CommitCharacterRelation
from data_access_logic.character.delete_character import DeleteCharacter
from data_access_logic.character.form import (
    CharacterCreateForm, CharacterMotivationCreateForm, CharacterNuanceCreateForm, CharacterRelationCreateForm,
    CharacterRelationUpdateForm,
    CharacterSkillCreateForm, CharacterUpdateForm, KnowledgeChange, KnowledgeForm,
)
from data_access_logic.character.read_appearance import ReadAppearance
from data_access_logic.character.read_knowable_rows import ReadKnowableRows
from data_access_logic.character.read_known_rows import ReadKnownRows
from data_access_logic.character.read_knowledge import ReadKnowledge
from data_access_logic.character.read_known_ideas import ReadKnownIdeas
from data_access_logic.character.commit_character_skill import CommitCharacterSkill
from data_access_logic.character.record import (
    CharacterHistoryRow, CharacterParameterRow, CharacterRelationHistoryRow, CharacterSkillHistoryRow,
)
from data_access_logic.character.update_character import UpdateCharacter
from data_access_logic.character.update_character_relation import UpdateCharacterRelation
from data_access_logic.character.update_knowledge import UpdateKnowledge
from data_access_logic.episode.read_cast_episodes import ReadCastEpisodes
from data_access_logic.episode.read_episode_brief import ReadEpisodeBrief
from data_access_logic.episode.read_episode_casting import ReadEpisodeCasting
from data_access_logic.episode_session import store
from data_access_logic.episode_session.add_ideas import AddIdeas
from data_access_logic.episode_session.read_knower_gaps import ReadKnowerGaps
from data_access_logic.episode_session.read_stage import ReadStage
from data_access_logic.episode_session.store import SessionStore
from data_access_logic.idea.alias import called
from data_access_logic.idea.commit_idea import CommitIdea
from data_access_logic.idea.form import IdeaCreateForm, IdeaUpdateForm
from data_access_logic.idea.models import IdeaDraft, IdeaDraftByAI, IdeaDraftsByAI
from data_access_logic.idea.record import IdeaHistoryRow
from data_access_logic.idea.update_idea import UpdateIdea
from data_access_logic.knowers import KnowerRow
from db.schema import (
    PERSONALITY_LEVELS, CharacterHistory, CharacterMotivation, CharacterNuance, CharacterRelation, Episode, Event,
    EventCharacter, EventSummary, Idea, IdeaHistory, Stamp, Story, get_env_session,
)
from tool import episode_session
from tool.test.episodes import episode_with_plot


def _histories(person: dict) -> list[str]:
    """「何年前、来歴」の一文から来歴だけを取る。"""
    return [history.split("、", 1)[1] for history in person["来歴(古い順)"]]


def _set_plot(world, plot_text: str) -> None:
    """画面でプロットを書いたことにする。"""
    with get_env_session() as s:
        plot = s.get_one(Episode, world.episode_id).plot
        assert plot is not None
        plot.text = plot_text
        s.commit()


def _known_names(ideas: list[dict]) -> list[str]:
    return [name["呼び名"] for idea in ideas for name in idea["知っている呼び名"]]


def _known_person(knowledge: dict, name: str) -> dict:
    return next(character for character in knowledge["知っている人物"] if character["名前"] == name)


def _member(members: list[dict], character_id: int) -> dict:
    return next(member for member in members if member["人物id"] == character_id)


# 前の話の本文にだけある言い回し。書き方の行(本番の写し)に出てくる語と重ならないものにする
PREVIOUS_LINE = "おっすテスト見本"


def _add_previous_episode(s, world) -> Episode:
    """太郎の台詞が一つある、話の一月前の話。"""
    return episode_with_plot(s, world.story_id, "前の話", "前",
                             main_text=f"「{PREVIOUS_LINE}」と太郎が笑った。", start="1200/03/01 12:00:00")


def test_new_character_knows_its_history(shown):
    result = shown(CommitCharacter(CharacterCreateForm(
        name="知る人テスト", text="説明", histories=[CharacterHistoryRow(start=1195, description="市で店を開く")])))

    assert result["histories"][0]["knowers"] == [{"knower_id": result["id"], "start": None}]


def test_knower_is_a_character(world):
    with pytest.raises(ValidationError):
        KnowerRow.model_validate({})
    with pytest.raises(ValidationError):
        KnowerRow.model_validate({"knower_id": world.character_ids[0], "location_id": world.location_id})
    with pytest.raises(ValueError, match="knowers.knower_id"):
        UpdateCharacter(CharacterUpdateForm(id=world.character_ids[0], histories=[
            CharacterHistoryRow(start=1190, description="知る相手のいない行", knowers=[KnowerRow(knower_id=10**9)])])).run()


def test_delete_character_removes_its_knower_rows(shown, world):
    taro, _ = world.character_ids
    other = shown(CommitCharacter(CharacterCreateForm(name="消える人", text="説明")))
    shown(UpdateCharacter(CharacterUpdateForm(id=taro, histories=[
        CharacterHistoryRow(start=1190, description="二人の秘密", knowers=[KnowerRow(knower_id=taro), KnowerRow(knower_id=other["id"])])])))
    shown(DeleteCharacter(character_id=other["id"]))

    [row] = shown(ReadKnowableRows(character_id=taro))["character_histories"]
    # 知った時刻を渡さなければ、知る人物の生まれから知る
    assert row["knowers"] == [{"knower_id": taro, "start": "1170/01/01 00:00:00"}]


def test_read_knowledge(shown, world):
    taro, hanako = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(
        id=taro, parameters=[CharacterParameterRow(appearance="背が高い")], text="太郎の芯", meme="- 今表: 太郎のミーム",
        principle="太郎の行動原理", plot="太郎の先の筋書き",
        histories=[CharacterHistoryRow(start=1190, description="太郎の秘密",
                                       knowers=[KnowerRow(knower_id=taro)])])))
    shown(UpdateCharacter(CharacterUpdateForm(
        id=hanako, parameters=[CharacterParameterRow(appearance="髪が赤い")], text="花子の芯", meme="- 裏: 花子のミーム",
        plot="花子の先",
        histories=[
            CharacterHistoryRow(start=1190, description="都の噂",
                                knowers=[KnowerRow(knower_id=hanako), KnowerRow(knower_id=taro)]),
            CharacterHistoryRow(start=1191, description="花子だけの秘密", knowers=[KnowerRow(knower_id=hanako)]),
            CharacterHistoryRow(start=1192, description="太郎も知る秘密",
                                knowers=[KnowerRow(knower_id=hanako), KnowerRow(knower_id=taro, start="1199/01/01")]),
            CharacterHistoryRow(start=1193, description="後で知る秘密",
                                knowers=[KnowerRow(knower_id=taro, start="1201/01/01")]),
            # 関係のある人物でも、知る相手に入っていなければ知らない
            CharacterHistoryRow(start=1194, description="花子が店を開く", knowers=[KnowerRow(knower_id=hanako)]),
            CharacterHistoryRow(start=1250, description="先のこと", knowers=[KnowerRow(knower_id=taro)])])))
    shown(UpdateIdea(IdeaUpdateForm(id=world.idea_id, histories=[
        IdeaHistoryRow(location_id=world.location_id, start="1150/01/01", name="テスト術", detail="都での呼び名",
                       knowers=[KnowerRow(knower_id=taro, start="1150/01/01")]),
        IdeaHistoryRow(location_id=world.neighbor_id, start="1150/01/01", name="村の隠し名",
                       knowers=[KnowerRow(knower_id=taro)]),
        # 始まりの空いた行と、話の時刻より後に始まる行は、知る相手に入っていても知らない
        IdeaHistoryRow(location_id=world.neighbor_id, name="いつからか分からない名", knowers=[KnowerRow(knower_id=taro)]),
        IdeaHistoryRow(location_id=world.neighbor_id, start="1250/01/01", name="先の名", knowers=[KnowerRow(knower_id=taro)]),
        # 効く場所の行でも、知る相手に入っていなければ知らない
        IdeaHistoryRow(location_id=world.location_id, start="1150/01/01", name="都の知られない名"),
        IdeaHistoryRow(location_id=world.neighbor_id, name="誰も知らない名")])))
    _set_plot(world, "市でテスト術を見せる")

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    me = result["自分"]
    assert (me["外見"], me["人物像"], me["ミーム"], me["行動原理"]) == ("背が高い", "太郎の芯", "- 今表: 太郎のミーム", "太郎の行動原理")
    assert "筋書き" not in me
    # 性格は本人にだけ渡す
    assert len(me["性格"]) == 15 and me["性格"]["誠実性"] in PERSONALITY_LEVELS
    assert _histories(me) == ["太郎の秘密"]
    hanako_known = _known_person(result, "テスト花子")
    assert (hanako_known["外見"], hanako_known["人物像"]) == ("髪が赤い", "花子の芯")
    assert "ミーム" not in hanako_known and "性格" not in hanako_known
    assert _histories(hanako_known) == ["都の噂", "太郎も知る秘密"]
    # アイデアの本文と本質の名前は渡さず、知っている履歴の行(呼び名と受け止め方)だけを渡す
    idea = next(idea for idea in result["知っているアイデア"]
                if "テスト術" in [name["呼び名"] for name in idea["知っている呼び名"]])
    assert set(idea) == {"種別", "知っている呼び名"}
    assert idea["知っている呼び名"] == [{"呼び名": "テスト術", "受け止め方": "都での呼び名"},
                                 {"呼び名": "村の隠し名", "受け止め方": None}]
    assert "テスト用の技術" not in str(result["知っているアイデア"])


def test_read_knowledge_tells_how_long_ago_instead_of_years(shown, world):
    taro, _ = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(id=taro, histories=[
        CharacterHistoryRow(start=1190, description="市に越してくる", knowers=[KnowerRow(knower_id=taro)]),
        CharacterHistoryRow(start=1200, description="店を継ぐ", knowers=[KnowerRow(knower_id=taro)])])))
    shown(UpdateCharacterRelation(CharacterRelationUpdateForm(id=world.relation_id, histories=[
        CharacterRelationHistoryRow(start=1195, description="市で再会する")])))

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    # 年の数は渡さず、今の時刻は月日・時間帯・時で、来歴は今からの隔たりで渡す(年だけ決めた行は年でだけ言う)
    assert "1200" not in json.dumps(result, ensure_ascii=False)
    assert result["いま"] == {"日付": "4月1日", "時間帯": "昼", "時刻": "12時ごろ"}
    assert result["自分"]["来歴(古い順)"] == ["10年前、市に越してくる", "今年、店を継ぐ"]
    relation = next(relation for relation in result["関係"] if relation["関係"] == "幼なじみ")
    assert relation["来歴(古い順)"] == ["5年前、市で再会する"]


def test_read_knowledge_at_the_latest_turn(shown, world):
    taro, hanako = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(id=taro, histories=[
        CharacterHistoryRow(start=1190, description="市に越してくる", knowers=[KnowerRow(knower_id=taro)]),
        CharacterHistoryRow(start=1203, description="店を畳む", knowers=[KnowerRow(knower_id=taro)])])))
    session = SessionStore(world.episode_id)
    episode_session.stage(session)
    session.add({"witness_ids": [], "turns": [{"character_id": taro, "time": "1203/05/01", "range": "三年が過ぎた"},
                                              {"character_id": hanako, "range": "太郎が来た"}]})

    # 人物役には年の数を渡さないので、手番のファイルにあるその人物の一番新しい手番の時刻で読む
    moment = episode_session._knowing(world.episode_id, taro, None)
    assert moment == {"episode_id": world.episode_id, "time": "1203/05/01"}
    result = shown(ReadKnowledge(character_id=taro, **moment))
    assert result["自分"]["来歴(古い順)"] == ["13年前、市に越してくる", "今年、店を畳む"]
    # 時刻の入った手番の無い人物は、話の時刻で読む
    assert episode_session._knowing(world.episode_id, hanako, None) == {"episode_id": world.episode_id}


def test_read_knowledge_events_the_character_was_at(shown, world, add_events, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(constants, "KNOWLEDGE_EVENT_TEXT_COUNT", 2)
    taro, hanako = world.character_ids
    add_events(("去年の会話", "1199/03/01 12:00:00", [taro, hanako]),
               ("先週の会話", "1200/03/25 12:00:00", [taro]),
               # 居合わせなかった出来事と、話の時刻より後の出来事は知らない
               ("花子だけの会話", "1200/03/30 12:00:00", [hanako]),
               ("話の後の会話", "1200/04/10 09:00:00", [taro]))

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    events = result["自分"]["居合わせた出来事(古い順)"]
    assert [(event["いつ"], event["名前"]) for event in events] == [
        ("1年前", "去年の会話"), ("1週間前", "先週の会話"), ("ついさっき", "テスト市")]
    # 新しいほうの出来事は本文で、それより前は要約で
    assert "本文" not in events[0] and events[0]["要約"] is None
    assert events[1]["本文"] == "先週の会話の本文"
    assert events[2]["居合わせた人物"] == ["テスト太郎", "テスト花子"]


def test_read_knowledge_at_a_time_without_episode(shown, world):
    taro, _ = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(id=taro, histories=[
        CharacterHistoryRow(start=1190, description="市に越してくる", knowers=[KnowerRow(knower_id=taro)]),
        CharacterHistoryRow(start=1203, description="店を畳む", knowers=[KnowerRow(knower_id=taro)])])))

    result = shown(ReadKnowledge(character_id=taro, time="1195/01/01"))

    assert result["自分"]["来歴(古い順)"] == ["5年前、市に越してくる"]
    # プロットが無いので、知っているアイデアは語から引くものだけ
    assert result["知っているアイデア"] == []
    with pytest.raises(ValueError):
        shown(ReadKnowledge(character_id=taro))


def test_read_knowledge_relation_histories_until_the_time(shown, world):
    shown(UpdateCharacterRelation(CharacterRelationUpdateForm(id=world.relation_id, histories=[
        CharacterRelationHistoryRow(start=1250, description="先に起きること"),
        CharacterRelationHistoryRow(start=1190, description="市で再会する"),
        CharacterRelationHistoryRow(description="年未定の構想")])))

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=world.character_ids[0]))

    relation = next(relation for relation in result["関係"] if relation["関係"] == "幼なじみ")
    assert relation["説明"] == "同じ通りで育った"
    assert _histories(relation) == ["市で再会する"]


def test_read_knowledge_leaves_out_undated_relations(shown, world):
    taro, _ = world.character_ids
    with get_env_session() as s:
        s.get_one(CharacterRelation, world.relation_id).start = None
        s.commit()

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    # いつからか決まっていない関係は、人物役にも語り部にも渡さない
    assert result["関係"] == [] and result["知っている人物"] == []
    assert shown(ReadStage(episode_id=world.episode_id))["知り合い"] == []


def test_read_knowledge_without_knowing(shown, world, mock_ai):
    taro, hanako = world.character_ids
    shown(CommitIdea(IdeaCreateForm(name="村の秘薬", kind="技術", text="村だけの薬", histories=[
        IdeaHistoryRow(location_id=world.neighbor_id, start="1150/01/01", name="秘薬",
                       knowers=[KnowerRow(knower_id=taro)])])))
    shown(CommitIdea(IdeaCreateForm(name="遠い技", kind="技術", text="村だけの技", histories=[
        IdeaHistoryRow(location_id=world.neighbor_id, name="遠い技")])))
    shown(CommitIdea(IdeaCreateForm(name="履歴の無い技", kind="技術", text="都の技")))

    _set_plot(world, "秘薬と遠い技と履歴の無い技")

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    # 芯は本人と関係のある人物が知る
    assert result["自分"]["人物像"] == "テスト太郎の説明"
    assert [(character["名前"], character["人物像"]) for character in result["知っている人物"]] == [("テスト花子", "テスト花子の説明")]
    # 履歴の行の知る相手に入っていれば知り、入っていなければ知らない。履歴の無いアイデアは住む場所に効いても知らない
    names = _known_names(result["知っているアイデア"])
    assert "秘薬" in names and "遠い技" not in names and "履歴の無い技" not in names


def test_read_knowledge_idea_history_only_by_knowers(shown, world, mock_ai):
    taro, hanako = world.character_ids
    idea = shown(CommitIdea(IdeaCreateForm(name="里の暦", kind="概念", text="里だけの数え方", histories=[
        IdeaHistoryRow(name="古い数え方", start="1150/01/01", detail="里では六千年台と記す",
                       knowers=[KnowerRow(knower_id=taro)])])))

    # 場所の空いた(どこでも効く)行でも、知る相手だけが知る
    def names(character_id: int) -> list[str]:
        [word] = shown(ReadKnownIdeas(episode_id=world.episode_id, character_id=character_id, words=["古い数え方"]))
        return _known_names(word["知っているアイデア"])
    assert "古い数え方" in names(taro)
    assert "古い数え方" not in names(hanako)
    # 作中の呼び名は、知る相手に関わらず、場所・時代に効く行から選ぶ
    with get_env_session() as s:
        assert called(s, [idea["id"]], world.location_id, Stamp.parse("1200/01/01"))[idea["id"]].name == "古い数え方"


def test_update_knowledge(shown, world, mock_ai):
    taro, hanako = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(id=hanako, histories=[
        CharacterHistoryRow(start=1191, description="花子の打ち明け話", knowers=[KnowerRow(knower_id=hanako)]),
        CharacterHistoryRow(start=1192, description="太郎が忘れる話", knowers=[KnowerRow(knower_id=hanako), KnowerRow(knower_id=taro)])])))
    idea = shown(CommitIdea(IdeaCreateForm(name="里の暗号", kind="概念", text="里だけの暗号", histories=[
        IdeaHistoryRow(name="符丁", detail="里の者だけが使う", knowers=[KnowerRow(knower_id=taro, start="1150/01/01")])])))
    rows = shown(ReadKnowableRows(character_id=hanako))
    told, forgotten = (row["id"] for row in rows["character_histories"])
    idea_row = shown(ReadKnowableRows(idea_id=idea["id"]))["idea_histories"][0]
    assert idea_row["name"] == "符丁"

    result = shown(UpdateKnowledge(KnowledgeForm(
        knower_id=taro,
        character_histories=[KnowledgeChange(id=told, known=True), KnowledgeChange(id=forgotten, known=False)],
        # 知る相手に入っている行は、知った時刻だけを直す
        idea_histories=[KnowledgeChange(id=idea_row["id"], known=True, start="1190/01/01")])))

    histories = [row["id"] for row in result["character_histories"]]
    assert told in histories and forgotten not in histories
    assert result == shown(ReadKnownRows(knower_id=taro))
    assert shown(ReadKnowableRows(idea_id=idea["id"]))["idea_histories"][0]["knowers"] == [
        {"knower_id": taro, "start": "1190/01/01 00:00:00"}]
    knowledge = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))
    assert _histories(_known_person(knowledge, "テスト花子")) == ["花子の打ち明け話"]


def test_read_knowable_rows_needs_one_source():
    with pytest.raises(ValueError):
        ReadKnowableRows()


def test_read_knowledge_only_ideas_in_the_plot(shown, world, mock_ai):
    taro, _ = world.character_ids
    shown(UpdateIdea(IdeaUpdateForm(id=world.idea_id, histories=[
        IdeaHistoryRow(location_id=world.location_id, start="1150/01/01", name="テスト術", detail="都での呼び名",
                       knowers=[KnowerRow(knower_id=taro)])])))
    shown(CommitIdea(IdeaCreateForm(name="テスト塩田", kind="施設", text="塩を作る浜", histories=[
        IdeaHistoryRow(location_id=world.location_id, name="塩の浜", detail="都の南の浜",
                       knowers=[KnowerRow(knower_id=taro)])])))
    _set_plot(world, "市でテスト術を見せる")

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    # 知っていても、プロットに名前の出ないアイデアは、はじめに読むデータに入れない(手番の要求に出たら語で引く)
    names = _known_names(result["知っているアイデア"])
    assert "テスト術" in names and "塩の浜" not in names


def test_read_known_ideas(shown, world, mock_ai):
    taro, hanako = world.character_ids
    shown(CommitIdea(IdeaCreateForm(name="テスト塩田", kind="施設", text="塩を作る浜", histories=[
        IdeaHistoryRow(location_id=world.location_id, start="1150/01/01", name="塩の浜", detail="都の南の浜",
                       knowers=[KnowerRow(knower_id=taro)])])))
    shown(CommitIdea(IdeaCreateForm(name="テスト泥鰻", kind="モンスター", text="水路の獣", histories=[
        IdeaHistoryRow(location_id=world.neighbor_id, name="テスト泥鰻", knowers=[KnowerRow(knower_id=hanako)])])))

    result = shown(ReadKnownIdeas(episode_id=world.episode_id, character_id=taro,
                                  words=["塩の浜の小屋", "テスト塩", "テスト泥鰻", "塩の浜の小屋"]))

    # 呼び名が語の一部か、語が呼び名の一部なら当たる。本質の名前(「テスト塩田」)では当てない(人物はその名を知らない)。
    # 知らない語(知る相手に入っていない)は空。同じ語は一度だけ
    assert [word["語"] for word in result] == ["塩の浜の小屋", "テスト塩", "テスト泥鰻"]
    assert result[0]["知っているアイデア"] == [
        {"種別": "施設", "知っている呼び名": [{"呼び名": "塩の浜", "受け止め方": "都の南の浜"}]}]
    assert "塩の浜" not in _known_names(result[1]["知っているアイデア"])
    assert result[2]["知っているアイデア"] == []
    assert "塩を作る浜" not in str(result)


def test_read_known_ideas_prefers_a_called_name_equal_to_the_word(shown, world, mock_ai):
    taro, _ = world.character_ids
    shown(CommitIdea(IdeaCreateForm(name="テスト網小屋の本質", kind="施設", text="網を繕う小屋", histories=[
        IdeaHistoryRow(location_id=world.location_id, start="1150/01/01", name="テスト網小屋", detail="浜の小屋",
                       knowers=[KnowerRow(knower_id=taro)])])))
    shown(CommitIdea(IdeaCreateForm(name="テスト網小屋の組の本質", kind="組織", text="小屋に集まる組", histories=[
        IdeaHistoryRow(location_id=world.location_id, start="1150/01/01", name="テスト網小屋の組", detail="浜の組",
                       knowers=[KnowerRow(knower_id=taro)])])))

    [word] = shown(ReadKnownIdeas(episode_id=world.episode_id, character_id=taro, words=["テスト網小屋"]))

    # 呼び名が語と同じアイデアがあれば、語を含むだけの呼び名(「テスト網小屋の組」)は返さない
    assert _known_names(word["知っているアイデア"]) == ["テスト網小屋"]


def test_add_ideas(shown, world):
    result = shown(AddIdeas(episode_id=world.episode_id, ideas=[
        IdeaDraft(keyword="テスト追加語", description="市で売る干し菓子", kind="物品"),
        IdeaDraft(keyword="テスト魔導", description="都の技術", kind="技術"),
        IdeaDraft(keyword="テスト花子", description="人の名前", kind="呼称")]))

    # 当たらなかった語だけを足し、既にある語と人名は足さない。アイデアの本文は返さない
    assert result == {"added": ["テスト追加語"], "kept": ["テスト魔導", "テスト花子"], "near": []}
    with get_env_session() as s:
        idea = s.scalars(select(Idea).where(Idea.name == "テスト追加語").order_by(Idea.id.desc())).first()
        assert idea is not None and (idea.kind, idea.text) == ("物品", "市で売る干し菓子")


def test_add_ideas_picks_a_kind_of_the_world(shown, world):
    # 星を表すアイデアがあれば、その下の分類の種別しか受けない(別の分類が増えないように)
    with get_env_session() as s:
        planet = Idea(name="テスト星の設定", kind="星", text="テスト用の星", histories=[IdeaHistory(location_id=world.planet_id, name="テスト星")])
        s.add(planet)
        s.flush()
        s.add(Idea(name="モンスター", kind="モンスター", text="分類", parent_idea_id=planet.id))
        s.commit()

    with pytest.raises(ValueError, match="種別は次から選ぶ: モンスター"):
        AddIdeas(episode_id=world.episode_id, ideas=[IdeaDraft(keyword="テスト泥鰻", kind="獣")]).run()
    assert shown(AddIdeas(episode_id=world.episode_id, ideas=[
        IdeaDraft(keyword="テスト泥鰻", description="水路の獣", kind="モンスター")]))["added"] == ["テスト泥鰻"]


# 花子は 1210 年から体格と外見が変わる
HANAKO_PARAMETERS = [
    CharacterParameterRow(sex="女", height=170.5, build="細身", appearance="髪が赤い"),
    CharacterParameterRow(start="1210/01/01", build="肩の厚い体", appearance="髪が白い")]
# 花子の装いは 1191 年から 1210 年まで木剣、1192 年から外套(1205 年に裾が焦げる)、1210 年から大剣
HANAKO_OUTFITS = {
    "木剣": [CharacterSkillHistoryRow(start="1191/01/01", end="1210/01/01", description="腰に木剣")],
    "外套": [CharacterSkillHistoryRow(start="1192/01/01", end="1205/01/01", description="灰色の外套"),
             CharacterSkillHistoryRow(start="1205/01/01", description="裾の焦げた灰色の外套")],
    "大剣": [CharacterSkillHistoryRow(start="1210/01/01", description="背に大剣")]}
# 袋の短刀は本人だけが知る
# (1190 年には `world` の来歴の行があり、始まりの同じ行は今ある行を使い回して知る相手を引き継ぐので、年をずらす)
HANAKO_SECRETS = [CharacterHistoryRow(start="1195/01/01", kind="隠し事", description="袋に短刀")]


def _dress(shown, character_id: int) -> None:
    for name, histories in HANAKO_OUTFITS.items():
        shown(CommitCharacterSkill(CharacterSkillCreateForm(
            character_id=character_id, name=name, kind="装い", histories=histories)))


def test_read_appearance(shown, world):
    shown(UpdateCharacter(CharacterUpdateForm(
        id=world.character_ids[1], parameters=HANAKO_PARAMETERS)))
    _dress(shown, world.character_ids[1])

    result = shown(ReadAppearance(character_id=world.character_ids[1], time="1200/01/01"))
    later = shown(ReadAppearance(character_id=world.character_ids[1], time="1220/01/01"))
    before = shown(ReadAppearance(character_id=world.character_ids[1], time="1180/01/01"))

    # 体格と外見は、その時刻までに始まった一番新しい行の値。装いは、身に着けている物ごとに、物の名前と、その時刻に効いている
    # 来歴の行の文と、いつから身に着けているか
    assert result == {"種別": "人物", "性別": "女", "背丈": 170.5, "体格": "細身",
                      "装い": [{"物": "木剣", "姿": "腰に木剣", "いつから": "9年前"},
                               {"物": "外套", "姿": "灰色の外套", "いつから": "8年前"}],
                      "外見": "髪が赤い"}
    # 終わり(`end`)の時刻からは、その来歴の行は効かない(物を手放した・移り変わった)。姿が移り変わっただけの外套は、
    # 前の行から続いているので、初めに身に着けた時から数える
    assert (later["体格"], later["外見"]) == ("肩の厚い体", "髪が白い")
    assert later["装い"] == [{"物": "外套", "姿": "裾の焦げた灰色の外套", "いつから": "28年前"},
                            {"物": "大剣", "姿": "背に大剣", "いつから": "10年前"}]
    assert before["装い"] == []


def test_read_knowledge_tells_kind_of_histories(shown, world):
    taro, hanako = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(id=hanako, histories=HANAKO_SECRETS)))
    _dress(shown, hanako)

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=hanako))
    others = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    # 種別の行は今も続いている物事なので、いつからかと種別を頭に付けて渡し、隠し事は知る相手(本人)だけが知る。
    # 装いは見た目にだけ入れ、スキルには入れない
    assert result["自分"]["来歴(古い順)"] == ["5年前から、隠し事: 袋に短刀"]
    outfit = [{"物": "木剣", "姿": "腰に木剣", "いつから": "9年前"}, {"物": "外套", "姿": "灰色の外套", "いつから": "8年前"}]
    assert result["自分"]["装い"] == outfit
    assert result["自分"]["スキル"] == []
    known = _known_person(others, "テスト花子")
    assert "5年前から、隠し事: 袋に短刀" not in known["来歴(古い順)"]
    assert known["装い"] == outfit
    # 年齢は本人にだけ渡す
    assert result["自分"]["年齢"] == 30
    assert "年齢" not in known


def test_read_knowledge_skips_unrelated_cast(shown, world):
    shown(CommitCharacter(CharacterCreateForm(name="初対面の人", text="説明")))

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=world.character_ids[0]))

    assert "初対面の人" not in [character["名前"] for character in result["知っている人物"]]


def _secrets(shown, world) -> None:
    """花子に知る相手の違う来歴を、アイデアに知る相手の違う履歴を足す(話の時刻は 1200 年)。"""
    taro, hanako = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(
        id=hanako,
        histories=[
            CharacterHistoryRow(start=1190, description="花子が店を開く"),
            CharacterHistoryRow(start=1195, description="花子の秘密",
                                knowers=[KnowerRow(knower_id=hanako), KnowerRow(knower_id=taro, start="1201/01/01")]),
            CharacterHistoryRow(start=1250, description="先のこと")])))
    shown(UpdateIdea(IdeaUpdateForm(id=world.idea_id, histories=[
        IdeaHistoryRow(location_id=world.location_id, start="1150/01/01", name="テスト術", detail="都での呼び名"),
        IdeaHistoryRow(name="術の真名", knowers=[KnowerRow(knower_id=taro)]),
        IdeaHistoryRow(start="1300/01/01", name="先の呼び名")])))


# 語り部の材料には、来歴・履歴を知る相手に関わらずすべて渡し、知る相手が人物に限られた行には、
# 話の時刻までに知った人物を「秘密」として添える。話の時刻より後に始まる来歴・履歴と、後で知る相手は出さない
HANAKO_HISTORIES = [
    # 今ある行を書き換えた行なので、知る相手は今のまま(無い)
    {"種別": None, "時期": "1190/01/01", "来歴": "花子が店を開く", "秘密": "作中の誰も知らない"},
    {"種別": None, "時期": "1195/01/01", "来歴": "花子の秘密", "秘密": "テスト花子だけが知る"}]
IDEA_HISTORIES = [
    {"呼び名": "術の真名", "受け止め方": None, "効く場所": None, "始まり": None, "終わり": None},
    {"呼び名": "テスト術", "受け止め方": "都での呼び名", "効く場所": "テスト都", "始まり": "1150/01/01 00:00:00", "終わり": None}]


def test_read_stage(shown, world):
    _, hanako = world.character_ids
    _secrets(shown, world)
    shown(UpdateCharacter(CharacterUpdateForm(id=hanako, parameters=HANAKO_PARAMETERS)))
    _dress(shown, hanako)

    result = shown(ReadStage(episode_id=world.episode_id))

    assert result["この話"]["プロット"] == "市で出会う"
    assert result["場所(広い順)"] == ["テスト星", "テスト都"]
    assert result["場所の説明"] == "テスト用の都"
    # 語り部には人物の表層と知り合いの組だけを渡し、芯・来歴・関係の説明・設定は渡さない
    hanako_row = _member(result["登場人物"], hanako)
    assert hanako_row == {"人物id": hanako, "名前": "テスト花子", "年齢": hanako_row["年齢"], "性別": "女",
                          "体格": "細身", "装い": ["腰に木剣", "灰色の外套"], "外見": "髪が赤い", "所属": []}
    taro, _ = world.character_ids
    assert result["知り合い"] == [{"人物id": [taro, hanako], "誰から": "テスト太郎", "誰へ": "テスト花子", "関係": "幼なじみ"}]
    assert set(result) == {"この話", "場所(広い順)", "場所の説明", "場所の来歴(古い順)", "登場人物", "知り合い",
                           "話の前の出来事(古い順)", "話のあいだの出来事(古い順)", "話の後の出来事(古い順。先回りしない)", "暦"}
    # 西暦の作品の暦は空。手番のファイルに写す分で、語り部は読まない
    assert result["暦"] is None


@pytest.fixture
def add_events(world):
    """(名前, 時刻, 居合わせた人物) の出来事を足す。本文は「<名前>の本文」。語り部は人物を問わず時刻で出来事を読み、
    テスト用の db には前に回した行が残るので、足した行はテストの終わりに消す。"""
    added: list[int] = []

    def add(*events: tuple[str, str, list[int]]) -> None:
        with get_env_session() as s:
            rows = [Event(name=name, text=f"{name}の本文", hidden=False, time=time, location_id=world.location_id,
                          event_characters=[EventCharacter(character_id=id_) for id_ in ids])
                    for name, time, ids in events]
            s.add_all(rows)
            s.commit()
            added.extend(row.id for row in rows)
    yield add
    with get_env_session() as s:
        s.execute(delete(EventSummary).where(EventSummary.event_id.in_(added)))
        s.execute(delete(EventCharacter).where(EventCharacter.event_id.in_(added)))
        s.execute(delete(Event).where(Event.id.in_(added)))
        s.commit()


def test_read_stage_events_around_the_episode(shown, world, add_events, monkeypatch):
    taro, hanako = world.character_ids
    monkeypatch.setattr(constants, "STAGE_EVENT_TEXT_COUNT", 1)
    # world の話(1200 年)には回すたびに出来事が足されるので、出来事の無い年に話を置く
    with get_env_session() as s:
        episodes = [episode_with_plot(s, world.story_id, title, title, start=start, end=end)
                    for title, start, end in (("前の話", "1700/03/01 12:00:00", None),
                                              ("この話", "1700/04/01 12:00:00", None),
                                              ("次の話", "1700/05/01 12:00:00", None))]
        s.commit()
        episode_id = episodes[1].id
    add_events(("前の話より前", "1700/02/20 12:00:00", [taro]),
               ("あいだの会話", "1700/03/20 09:00:00", [hanako]),
               # 人物の居合わせない出来事も渡す
               ("都の祭り", "1700/03/31 10:00:00", []),
               # 終わりの空いた話は、その日のうちが「あいだ」
               ("話の日の会話", "1700/04/01 20:00:00", [taro, hanako]),
               ("話の後の会話", "1700/04/10 09:00:00", [taro, hanako]),
               ("次の話より後", "1700/05/02 12:00:00", [taro]))

    with get_env_session() as s:
        ids = {event.name: event.id for event in s.scalars(select(Event).where(Event.name.in_(
            ["あいだの会話", "都の祭り", "話の日の会話", "話の後の会話"])))}
        s.add_all(EventSummary(event_id=ids[name], source_hash="x", text=f"{name}の要約") for name in ids)
        s.commit()

    result = shown(ReadStage(episode_id=episode_id))

    def names(key: str) -> list[str]:
        return [event["名前"] for event in result[key]]
    # 前の話の時刻から次の話の時刻の手前まで
    assert names("話の前の出来事(古い順)") == ["あいだの会話", "都の祭り"]
    assert names("話のあいだの出来事(古い順)") == ["話の日の会話"]
    assert names("話の後の出来事(古い順。先回りしない)") == ["話の後の会話"]
    # 話のあいだと、話の前の新しい STAGE_EVENT_TEXT_COUNT 件は本文で、それより前と話の後は要約で渡す
    assert [event.get("要約") or event["本文"] for key in ("話の前の出来事(古い順)", "話のあいだの出来事(古い順)")
            for event in result[key]] == ["あいだの会話の要約", "都の祭りの本文", "話の日の会話の本文"]
    talk = result["話の後の出来事(古い順。先回りしない)"][0]
    assert talk["要約"] == "話の後の会話の要約"
    assert talk["居合わせた人物"] == ["テスト太郎", "テスト花子"]
    assert talk["場所"] == "テスト都"


def test_read_knower_gaps(shown, world):
    taro, hanako = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(id=taro, histories=[
        CharacterHistoryRow(start=1190, description="テスト花子と市で会う", knowers=[KnowerRow(knower_id=taro)]),
        # 同じ出来事のうち、テスト花子が知るはずの所だけを分けた行
        CharacterHistoryRow(start=1190, description="市で会って名乗り合う",
                            knowers=[KnowerRow(knower_id=taro), KnowerRow(knower_id=hanako, start="1190/01/01")]),
        CharacterHistoryRow(start=1191, description="テスト花子と組む",
                            knowers=[KnowerRow(knower_id=taro), KnowerRow(knower_id=hanako, start="1191/01/01")]),
        # 話の時刻より後に知る行と、話の時刻より後に起きた行
        CharacterHistoryRow(start=1192, description="テスト花子に打ち明ける",
                            knowers=[KnowerRow(knower_id=taro), KnowerRow(knower_id=hanako, start="1250/01/01")]),
        CharacterHistoryRow(start=1250, description="テスト花子と別れる", knowers=[KnowerRow(knower_id=taro)]),
        CharacterHistoryRow(description="テスト花子との先の構想")])))

    gaps = shown(ReadKnowerGaps(episode_id=world.episode_id))

    hanako_named = {"id": hanako, "name": "テスト花子"}
    assert [(gap["character"]["id"], gap["description"], gap["unknowing"]) for gap in gaps] == [
        (taro, "テスト花子と市で会う", [hanako_named]),
        (taro, "テスト花子に打ち明ける", [hanako_named])]
    # 同じ始まりで、抜けた人物がもう知っている行を添える
    assert [(cover["description"], cover["knowing"]) for cover in gaps[0]["covered_by"]] == [
        ("市で会って名乗り合う", [hanako_named])]
    assert gaps[1]["covered_by"] == []


def test_read_episode_brief(shown, world, mock_ai, monkeypatch):
    taro, hanako = world.character_ids
    _secrets(shown, world)
    session = SessionStore(world.episode_id)
    episode_session.stage(session)
    [turn] = session.add({"witness_ids": [], "turns": [{"character_id": taro, "range": "日が暮れた"}]})
    _play(session, turn.id, {"action": "テスト術で灯をともす"})
    sources = []

    def generate(prompt, output, *args, **kwargs):
        # 設定の語は、話のセッションの行に出た語だけを挙げたことにする
        if output is IdeaDraftsByAI:
            sources.append(prompt)
            return output(ideas=[IdeaDraftByAI(keyword="テスト術", description="灯をともす術", kind="技術")] if "テスト術" in prompt else [])
        return mock_ai.generate(prompt, output, *args, **kwargs)
    monkeypatch.setattr(ai_client, "generate", generate)

    # 作者の断片があっても、話のセッションの行から語を挙げる
    with get_env_session() as s, s.begin():
        s.get_one(Episode, world.episode_id).main_text = "市で二人が出会った。"

    result = shown(ReadEpisodeBrief(episode_id=world.episode_id))

    episode = result["この話"]
    hanako_row = _member(episode["登場人物"], hanako)
    assert hanako_row["来歴(古い順)"] == HANAKO_HISTORIES
    # 本文を書く材料には、話の時刻より先の筋(筋書き)・関わった話・関係を渡さない
    assert "筋書き" not in hanako_row
    assert not {"関わった話(古い順)", "登場人物の関係"} & set(episode)
    # 語はプロットと話のセッションの行から、元ごとに挙げる
    assert any("市で出会う" in prompt for prompt in sources)
    assert any("テスト術で灯をともす" in prompt for prompt in sources)
    ideas = {idea["アイデアid"]: idea for idea in episode["設定"]}
    idea = ideas[world.idea_id]
    assert idea["名前"] == "テスト術"
    assert idea["履歴(古い順)"] == IDEA_HISTORIES

    # 差分を入れ終えた話のセッションの行は、直す前の呼び名を拾うので語の元にしない
    session.mark_applied()
    sources.clear()
    shown(ReadEpisodeBrief(episode_id=world.episode_id))
    assert sources and not any("テスト術で灯をともす" in prompt for prompt in sources)


def test_read_episode_brief_gives_no_style_samples(shown, world, mock_ai):
    with get_env_session() as s:
        _add_previous_episode(s, world)
        s.commit()

    brief = shown(ReadEpisodeBrief(episode_id=world.episode_id))

    # 前の話の本文は、言い回しの見本として渡さない(言い回しは書き方と口調の行で決める)
    assert "文体の見本(古い順)" not in brief
    assert PREVIOUS_LINE not in json.dumps(brief, ensure_ascii=False)


def test_read_episode_brief_marks_first_appearances(shown, world, mock_ai):
    taro, hanako = world.character_ids
    with get_env_session() as s:
        # 花子は、この作品では名前が出ただけで、ほかの作品にだけ姿を見せている
        episode_with_plot(s, world.story_id, "前の話", character_ids=[taro], mentioned_ids=[hanako],
                          main_text="本文。", start="1200/01/01 12:00:00")
        other = Story(name="ほかの作品", text="")
        s.add(other)
        s.flush()
        episode_with_plot(s, other.id, "ほかの作品の話", character_ids=[hanako],
                          main_text="本文。", start="1200/01/02 12:00:00")
        s.commit()

    members = shown(ReadEpisodeBrief(episode_id=world.episode_id))["この話"]["登場人物"]

    assert not _member(members, taro)["初登場"]
    assert _member(members, hanako)["初登場"]


TARO, HANAKO, STRANGER = 1, 2, 3


def _staged() -> SessionStore:
    """太郎と花子が知り合いで、二人と初対面の人がいる話の手番のファイル。"""
    session = SessionStore(1)
    session.set_stage({TARO: "テスト太郎", HANAKO: "テスト花子", STRANGER: "見知らぬ人"},
                      {(HANAKO, TARO): "テスト太郎", (TARO, HANAKO): "テスト花子"})
    return session


def _play(session: SessionStore, record_id: int, move: dict) -> store.Record:
    """内心 → 行動 → セリフの順に beats にして一手を入れる。"""
    beats = [{"type": kind, "value": move[kind]} for kind in ("thought", "action", "speech") if move.get(kind)]
    record, _ = session.answer(record_id, beats, move.get("aim"))
    return record


def _ids(records: list[store.Record]) -> list[int]:
    return [record.id for record in records]


def test_stage_copies_the_cast_and_the_acquaintances(shown, world):
    taro, hanako = world.character_ids
    session = SessionStore(world.episode_id)
    # 登場人物を写すまでは、手番を足せない
    with pytest.raises(ValueError, match="stage"):
        session.add({"witness_ids": [], "turns": [{"character_id": taro, "range": "一手"}]})

    episode_session.stage(session)

    state = session.load()
    assert state.cast == {taro: "テスト太郎", hanako: "テスト花子"}
    # 知り合いの組ごとに、見聞きする人物が呼ぶ名前を写す(関係の行が片方の向きにしか無くても、互いに名前で知っている)
    assert state.names == {f"{taro}:{hanako}": "テスト花子", f"{hanako}:{taro}": "テスト太郎"}


def test_session_turns():
    session = _staged()
    taro_turn, hanako_turn = _ids(session.add({"witness_ids": [], "turns": [
        {"character_id": TARO, "time": "1200/04/01 12:00", "range": "市で花子を見かけた"},
        {"character_id": HANAKO, "range": "太郎が手を振った"}]}))

    assert session.turn(HANAKO)["status"] == "waiting"
    # 人物役には番の行の時刻を、年を抜いた今の時刻で渡す。時刻の無い行には何も足さない
    assert session.turn(TARO)["record"] == {"id": taro_turn, "いま": {"日付": "4月1日", "時間帯": "昼", "時刻": "12時ごろ"},
                                            "seen": [], "request": "市で花子を見かけた"}
    with pytest.raises(ValueError, match="まだ番が来ていない"):
        _play(session, hanako_turn, {"action": "手を振り返す"})

    _play(session, taro_turn, {"thought": "久しぶりだ", "action": "手を振る", "speech": "よう"})
    assert session.turn(HANAKO)["status"] == "turn"
    with pytest.raises(ValueError, match="行動かセリフの beat が無い"):
        _play(session, hanako_turn, {"thought": "おう"})
    _play(session, hanako_turn, {"action": "手を振り返す"})
    with pytest.raises(ValueError, match="もう一手が入っている"):
        _play(session, hanako_turn, {"action": "もう一度"})

    assert session.turn(TARO)["status"] == "waiting"
    records = session.load().records
    assert [(record.character_id, record.kind) for record in records] == [(TARO, "人物"), (HANAKO, "人物")]
    assert records[0].answer is not None
    assert (records[0].answer.shown(), records[0].time) == ("手を振る「よう」", "1200/04/01 12:00")
    assert session.actor_time(TARO) == "1200/04/01 12:00"
    assert session.actor_time(HANAKO) is None


def test_answers_are_written_one_file_per_record():
    session = _staged()
    [turn] = session.add({"witness_ids": [], "turns": [{"character_id": TARO, "range": "一手"}]})
    _play(session, turn.id, {"action": "見上げる", "aim": "空を見る"})

    # 行のファイルは語り部だけが書き、一手は行ごとのファイルに入る(同時に動く人物役が書き合わない)
    rows = json.loads((session.dir / "session.json").read_text(encoding="utf-8"))["records"]
    assert "answer" not in rows[0]
    assert json.loads((session.dir / "answers" / f"{turn.id}.json").read_text(encoding="utf-8")) == {
        "beats": [{"type": "action", "value": "見上げる"}], "aim": "空を見る"}
    answer = session.load().records[0].answer
    assert answer is not None and answer.shown() == "見上げる"


def test_narration_and_moves_reach_the_witnesses_once():
    session = _staged()
    narration, taro_turn = _ids(session.add({"narration": "市に鐘が鳴った", "witness_ids": [TARO, HANAKO], "turns": [
        {"character_id": TARO, "time": "1200/04/01 12:00", "range": "鐘を聞いての一手"}]}))

    # 語りの行は手番に数えず、見聞きする人物の番に届く
    assert session.turn(TARO)["record"] == {"id": taro_turn, "いま": {"日付": "4月1日", "時間帯": "昼", "時刻": "12時ごろ"},
                                            "seen": ["市に鐘が鳴った"], "request": "鐘を聞いての一手"}
    _play(session, taro_turn, {"thought": "花子だ", "action": "手を振る", "speech": "よう", "aim": "気づかせる"})
    [hanako_turn] = _ids(session.add({"witness_ids": [TARO], "turns": [{"character_id": HANAKO, "range": "返事"}]}))
    # ほかの人物の一手は行動とセリフだけが名前付きで届き、内心・狙いは届かない
    assert session.turn(HANAKO)["record"]["seen"] == ["市に鐘が鳴った", "テスト太郎: 手を振る「よう」"]
    _play(session, hanako_turn, {"action": "笑う"})
    [taro_next] = _ids(session.add({"witness_ids": [], "turns": [{"character_id": TARO, "range": "次の一手"}]}))
    # 前の番で受け取った語りと、自分の一手は届け直さない
    assert session.turn(TARO)["record"]["seen"] == ["テスト花子: 笑う"]

    assert [played["seen"] for played in session.played(TARO)] == [["市に鐘が鳴った"]]
    first = session.load().records[0]
    assert (first.id, first.kind, first.character_id, first.witnesses, first.time) == (
        narration, "語り", None, [TARO, HANAKO], "1200/04/01 12:00")
    with pytest.raises(ValueError, match="人物の行でない"):
        _play(session, narration, {"action": "鳴らす"})
    assert _ids(session.clear(taro_next)) == [taro_next]
    assert len(session.clear()) == 3


def test_add_checks_the_witnesses():
    session = _staged()
    turn = {"character_id": TARO, "range": "一手"}

    with pytest.raises(ValueError, match="知り合いでない"):
        session.add({"witness_ids": [HANAKO, STRANGER], "turns": [turn]})
    with pytest.raises(ValueError, match="登場人物でない"):
        session.add({"witness_ids": [99], "turns": [turn]})
    with pytest.raises(ValueError, match="登場人物でない"):
        session.add({"witness_ids": [], "turns": [{"character_id": 99, "range": "一手"}]})
    with pytest.raises(ValueError, match="witness_ids"):
        session.add({"narration": "鐘が鳴った", "turns": []})
    with pytest.raises(ValueError, match="turns か narration"):
        session.add({"witness_ids": [], "turns": []})
    # 見聞きする人物を渡し忘れた手番は、一手が誰にも届かないまま進むので断る
    with pytest.raises(ValueError, match="見聞きする人物"):
        session.add({"turns": [turn]})
    # 欄の名を書き違えると、黙って空のまま進むので断る
    with pytest.raises(ValueError, match="知らない欄"):
        session.add({"witnesses": [HANAKO], "turns": [turn]})
    assert session.load().records == []
    # 手番の無い語りは、時刻を渡さなければ断り、渡せばその時刻で入る
    with pytest.raises(ValueError, match="語りの時刻"):
        session.add({"narration": "半刻が過ぎた", "witness_ids": [TARO], "turns": []})
    [alone_narration] = session.add({"narration": "半刻が過ぎた", "witness_ids": [TARO], "time": "1200/04/01 12:30",
                                     "turns": []})
    assert alone_narration.time == "1200/04/01 12:30"
    # 誰にも見せない一手は、空を渡せば通る
    [alone] = session.add({"turns": [{"character_id": TARO, "range": "一人で考える", "witness_ids": []}]})
    assert alone.witnesses == []

    # 語りは知り合いでなくても届く。手番ごとの見聞きする人物は、語りの人物に代わる
    added = session.add({"narration": "鐘が鳴った", "witness_ids": [TARO, HANAKO, STRANGER],
                         "turns": [{"character_id": TARO, "range": "一手", "witness_ids": [HANAKO]}]})
    assert [record.witnesses for record in added] == [[TARO, HANAKO, STRANGER], [HANAKO]]
    # 語りは、見聞きする人物に入れなくても、一緒に足す手番の人物に届く
    narration, own_turn = session.add({"narration": "風が吹いた", "witness_ids": [HANAKO],
                                       "turns": [{"character_id": TARO, "range": "風を受けての一手"}]})
    assert narration.witnesses == [HANAKO, TARO] and own_turn.witnesses == [HANAKO]


def _run(command: str, **values) -> Any:
    return episode_session.run(episode_session.argparse.Namespace(command=command, **values))


def test_read_after_shows_the_moves_and_the_open_turns():
    session = _staged()
    narration, taro_turn, hanako_turn = _ids(session.add({
        "narration": "市に鐘が鳴った", "witness_ids": [TARO, HANAKO],
        "turns": [{"character_id": TARO, "range": "一手"}, {"character_id": HANAKO, "range": "一手"}]}))
    _play(session, taro_turn, {"thought": "鐘だ", "action": "見上げる", "aim": "鐘の元を探す"})

    rows = _run("read", episode=session.episode_id, after=narration)
    # 語り部の読む行は、人物を名前にし、空の欄を出さない。一手の欄の無い人物の行が、まだ埋まっていない手番
    assert rows == [
        {"id": taro_turn, "kind": "人物", "character": "テスト太郎", "witnesses": [HANAKO], "request": "一手",
         "answer": {"beats": [{"type": "thought", "value": "鐘だ"}, {"type": "action", "value": "見上げる"}],
                    "aim": "鐘の元を探す"}},
        {"id": hanako_turn, "kind": "人物", "character": "テスト花子", "witnesses": [TARO], "request": "一手"}]
    assert [row["id"] for row in _run("read", episode=session.episode_id, after=None)] == [narration, taro_turn, hanako_turn]


def test_add_answer_and_clear_return_only_what_the_caller_lacks():
    session = _staged()
    added = _run("add", episode=session.episode_id, turns=None, character=TARO, sense=None, want=None, range="市に着いた",
                 seen_as=None, witness=f"{HANAKO}", time=None, narration="市に鐘が鳴った")
    # 書いたばかりの要求・語りは返さない
    narration, taro_turn = added
    assert added == [{"id": narration["id"], "kind": "語り", "character": None},
                     {"id": taro_turn["id"], "kind": "人物", "character": "テスト太郎"}]
    # 一手を入れると、語り部に返す一行が返る(人物役はそれをそのまま返す)
    assert _run("answer", episode=session.episode_id, record=taro_turn["id"],
                beat=[["action", "見回す"], ["speech", "さて"]], aim=None, to=None) == {
        "reply": f"終わった {taro_turn['id']}: 見回す「さて」 → 語り部"}
    session.add({"witness_ids": [], "turns": [{"character_id": HANAKO, "range": "太郎が来た"}]})
    # 消した手番の人物を返すので、取り消しを送る人物役を読み直さずに分かる
    assert _run("clear", episode=session.episode_id, from_record=taro_turn["id"]) == {
        "episode_id": session.episode_id, "deleted": 2, "turns": 2, "characters": ["テスト太郎", "テスト花子"]}


def test_close_keeps_each_actors_outcome_until_replayed():
    session = _staged()
    [turn] = session.add({"witness_ids": [HANAKO], "turns": [{"character_id": TARO, "range": "名乗る"}]})
    _play(session, turn.id, {"action": "名乗る", "speech": "太郎だ"})

    outcome = session.close(TARO, {"histories": ["市で見知らぬ人と会った"],
                                   "met": [{"name": "見知らぬ人", "relation": "市で会った人", "history": "名乗った"}]})

    # 知り合った相手は名前で受け、登場人物の id に直す
    assert outcome["met"] == [{"character_id": STRANGER, "relation": "市で会った人", "history": "名乗った"}]
    tied = session.close(TARO, {"ties": [{"name": "テスト花子", "history": "からかわれて言い返した"}]})
    assert tied["ties"] == [{"character_id": HANAKO, "history": "からかわれて言い返した"}]
    with pytest.raises(ValueError, match="知らない欄"):
        session.close(TARO, {"ties": [{"name": "テスト花子", "relation": "幼なじみ", "history": "会った"}]})
    outcome = session.close(TARO, {"histories": ["市で見知らぬ人と会った"],
                                   "met": [{"name": "見知らぬ人", "relation": "市で会った人", "history": "名乗った"}]})
    assert session.written()[0] == [{key: value for key, value in outcome.items() if key != "motivations"}]
    with pytest.raises(ValueError, match="登場人物でない"):
        session.close(TARO, {"met": [{"name": "話に出ない人", "relation": "知人", "history": "会った"}]})
    with pytest.raises(ValueError, match="知らない欄"):
        session.close(TARO, {"history": "欄の名の書き違い"})
    # 演じ直すと差分は古くなるので、行を消すと差分も消える
    session.clear(turn.id)
    assert session.written() == ([], [])


def test_apply_writes_the_actors_outcomes(world, mock_ai):
    taro, hanako = world.character_ids
    session = SessionStore(world.episode_id)
    episode_session.stage(session)
    [turn] = session.add({"witness_ids": [hanako], "turns": [{"character_id": taro, "range": "声をかける"}]})
    _play(session, turn.id, {"action": "手を振る", "speech": "よう、花子"})
    session.close(taro, {"histories": ["市で花子に声をかけた"]})
    # 締めていない人物がいれば、何も入れずに断る(あとから足すと、締めた人物の差分が二重に入る)
    with pytest.raises(ValueError, match="締めていない人物: テスト花子"):
        episode_session.apply(session)
    session.close(hanako, {})

    assert "よう、花子" in session.text()

    applied = episode_session.apply(session)

    assert not mock_ai.calls
    assert applied["histories"] == 1
    # 差分を入れ終えた行は語の元にせず、消して演じ直せばまた元にする
    assert session.text() == ""
    session.clear()
    session.add({"witness_ids": [hanako], "narration": "雨が降り出す", "time": "1200/04/01 13:00"})
    assert "雨が降り出す" in session.text()
    with get_env_session() as s:
        assert s.scalars(select(CharacterHistory).where(
            CharacterHistory.character_id == taro, CharacterHistory.description == "市で花子に声をかけた")).one()


def test_close_and_apply_write_the_actors_habits(world, mock_ai, shown):
    taro, hanako = world.character_ids
    old = shown(CommitCharacterNuance(CharacterNuanceCreateForm(
        character_id=taro, situation="花子に頼むとき", target_character_id=hanako, text="長々と前置きする")))["id"]
    session = SessionStore(world.episode_id)
    episode_session.stage(session)
    [turn] = session.add({"witness_ids": [hanako], "turns": [{"character_id": taro, "range": "頼む"}]})
    _play(session, turn.id, {"action": "目で合図する", "speech": "頼む"})
    with pytest.raises(ValueError, match="登場人物でない"):
        session.close(taro, {"habits": [{"situation": "s", "partner": "話に出ない人", "text": "t", "replaces": None}]})
    with pytest.raises(ValueError, match="知らない欄"):
        session.close(taro, {"habits": [{"scene": "s", "text": "t"}]})

    outcome = session.close(taro, {"habits": [
        {"situation": "花子に頼むとき", "partner": "テスト花子", "text": "目で合図するだけで済ませる", "replaces": old},
        {"situation": "市を歩くとき", "partner": None, "text": "人波の端を選ぶ", "replaces": None}]})

    # 名前で受けた相手は id に直し、癖の増減の形で持つ
    assert "habits" not in outcome
    assert outcome["nuance_changes"][0] == {
        "character_id": taro, "kind": "癖", "situation": "花子に頼むとき", "target_character_id": hanako,
        "text": "目で合図するだけで済ませる", "replaces_nuance_id": old}
    session.close(hanako, {})
    applied = episode_session.apply(session)

    assert sorted(applied["nuances"]) == [
        "テスト太郎: 市を歩くとき → 人波の端を選ぶ", "テスト太郎: 花子に頼むとき → 目で合図するだけで済ませる"]
    time = Stamp.parse("1200/04/01 12:00:01")
    with get_env_session() as s:
        rows = {row.text: row for row in s.scalars(select(CharacterNuance).where(CharacterNuance.character_id == taro))}
        # 変わった癖は前の行を話の差分の時刻で終え、変わった後の行を足す
        assert rows["長々と前置きする"].end == time
        assert (rows["目で合図するだけで済ませる"].start, rows["目で合図するだけで済ませる"].target_character_id) == (time, hanako)


def _motivate(shown, character_id: int, start: str, strength: int, text: str, end: str | None = None) -> int:
    return shown(CommitCharacterMotivation(CharacterMotivationCreateForm(
        character_id=character_id, start=start, end=end, strength=strength, text=text)))["id"]


def test_read_knowledge_tells_own_motivations_and_past_ones(shown, world):
    taro, hanako = world.character_ids
    # 強さが変わっただけで終えた行は、同じ中身の効いている行があるので昔に入れない
    _motivate(shown, taro, "1199/01/01", 2, "市に店を持ちたい", end="1200/01/01")
    shop = _motivate(shown, taro, "1200/01/01", 4, "市に店を持ちたい")
    _motivate(shown, taro, "1198/01/01", 5, "花子に謝りたい", end="1199/06/01")
    # 話の時刻より後に生まれる思いと、話のあとで終わる思い(話の時刻ではまだ効いている)
    _motivate(shown, taro, "1250/01/01", 5, "先の思い")
    later = _motivate(shown, taro, "1199/01/01", 1, "話のあとで果たす思い", end="1201/01/01")
    _motivate(shown, hanako, "1199/01/01", 3, "花子の思い")

    me = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))["自分"]

    assert [(row["モチベーションid"], row["強さ"][0], row["内容"]) for row in me["モチベーション(強い順)"]] == [
        (shop, "4", "市に店を持ちたい"), (later, "1", "話のあとで果たす思い")]
    assert [(row["強さ"][0], row["内容"]) for row in me["昔のモチベーション(強い順)"]] == [("5", "花子に謝りたい")]
    # 昔の行は指して変えられないので、id を渡さない
    assert all("モチベーションid" not in row for row in me["昔のモチベーション(強い順)"])
    # ほかの人物の内心は渡さない
    hanako_known = _known_person(shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro)), "テスト花子")
    assert "花子の思い" not in str(hanako_known)


def test_read_knowledge_gives_motivations_up_to_the_limit_by_strength(shown, world):
    taro, _ = world.character_ids
    for index in range(constants.KNOWLEDGE_MOTIVATION_LIMIT):
        _motivate(shown, taro, "1199/01/01", 3, f"並の思い{index}")
    _motivate(shown, taro, "1199/01/01", 5, "強い昔の思い", end="1199/06/01")
    _motivate(shown, taro, "1199/01/01", 1, "弱い思い")

    me = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))["自分"]

    texts = [row["内容"] for row in me["モチベーション(強い順)"] + me["昔のモチベーション(強い順)"]]
    assert len(texts) == constants.KNOWLEDGE_MOTIVATION_LIMIT
    assert "強い昔の思い" in texts and "弱い思い" not in texts


def test_close_and_apply_change_the_actors_motivations(world, mock_ai, shown):
    taro, hanako = world.character_ids
    shop = _motivate(shown, taro, "1199/01/01", 2, "市に店を持ちたい")
    apology = _motivate(shown, taro, "1199/01/01", 3, "花子に謝りたい")
    hanakos = _motivate(shown, hanako, "1199/01/01", 3, "花子の思い")
    session = SessionStore(world.episode_id)
    episode_session.stage(session)
    [turn] = session.add({"witness_ids": [hanako], "turns": [{"character_id": taro, "range": "謝る"}]})
    _play(session, turn.id, {"action": "頭を下げる", "speech": "悪かった"})
    with pytest.raises(ValueError, match="知らない欄"):
        session.close(taro, {"motivations": [{"motivation_id": shop, "strength": 4}]})
    session.close(taro, {"histories": ["花子に謝った"], "motivations": [
        {"id": shop, "strength": 4, "text": None}, {"id": apology, "strength": 0, "text": None},
        {"id": None, "strength": 2, "text": "花子と市を歩きたい"},
        # ほかの人物の行は指せないので捨てる
        {"id": hanakos, "strength": 0, "text": None}]})
    session.close(hanako, {})

    applied = episode_session.apply(session)

    assert sorted(applied["motivations"]) == ["テスト太郎: 市に店を持ちたい(強さ 4)", "テスト太郎: 花子と市を歩きたい(強さ 2)"]
    assert sorted(applied["ended_motivations"]) == ["テスト太郎: 市に店を持ちたい", "テスト太郎: 花子に謝りたい"]
    # 差分は話の時刻(12:00:00)の 1 秒後に入る
    time = Stamp.parse("1200/04/01 12:00:01")
    with get_env_session() as s:
        rows = {row.id: row for row in s.scalars(select(CharacterMotivation).where(
            CharacterMotivation.character_id.in_([taro, hanako]))).all()}
        assert rows[shop].end == time and rows[apology].end == time and rows[hanakos].end is None
        added = [row for row in rows.values() if row.start == time]
        assert sorted((row.text, row.strength) for row in added) == [
            ("市に店を持ちたい", 4), ("花子と市を歩きたい", 2)]


def test_add_one_turn_from_arguments():
    session = _staged()
    args = episode_session.argparse.Namespace(character=TARO, sense="鐘の音が背に響く", want=[["speech", "鐘だと声を上げる"]],
                                              range="鐘を聞いての一手", seen_as=None, witness=f"{HANAKO}",
                                              time="1200/04/01 12:00", narration="市に鐘が鳴った")

    narration, turn = session.add(episode_session._turn_from_args(args))

    assert (narration.kind, narration.text, narration.witnesses) == ("語り", "市に鐘が鳴った", [HANAKO, TARO])
    assert turn.request is not None
    assert (turn.character_id, turn.witnesses, turn.time) == (TARO, [HANAKO], "1200/04/01 12:00")
    # 要求は見出しを付けずに、感じたこと → してほしいこと → 動いてよい幅の順で人物役に渡る
    assert turn.request.text() == "鐘の音が背に響く\n鐘だと声を上げる\n鐘を聞いての一手"
    # 誰にも見せない手番は空の文字列で渡す
    alone = episode_session.argparse.Namespace(character=HANAKO, sense=None, want=None, range="一人で考える", seen_as=None,
                                               witness="", time=None, narration=None)
    [alone_turn] = session.add(episode_session._turn_from_args(alone))
    assert alone_turn.witnesses == []
    # いま開いている自分の番の行を読む。番でなければ、待ちきれずにまだだと返す
    assert episode_session.read_turn(session, TARO)["record"]["id"] == turn.id
    assert episode_session.read_turn(session, HANAKO)["status"] == "waiting"


def test_clear_lets_the_actors_play_again():
    session = _staged()
    session.add({"witness_ids": [], "turns": [{"character_id": TARO, "range": "市に着いた"}]})
    assert session.turn(HANAKO)["status"] == "waiting"

    assert len(session.clear()) == 1
    assert session.load().records == []
    # 登場人物と知り合いの組は残るので、stage を読み直さずに足せる
    [turn] = session.add({"witness_ids": [], "turns": [{"character_id": HANAKO, "range": "市に着いた"}]})
    # 前の埋まっていない手番が消えたので、新しい手番が回る
    assert session.turn(HANAKO)["status"] == "turn"
    # 消した行の id は使い直さない(止めた人物役が、古い行の id に一手を入れないように)
    assert turn.id == 2


def test_clear_from_a_record_replays_from_there():
    session = _staged()
    first, second, third = _ids(session.add({"witness_ids": [], "turns": [
        {"character_id": TARO, "range": "市に着いた"}, {"character_id": HANAKO, "range": "太郎が来た"},
        {"character_id": TARO, "range": "花子が笑った"}]}))
    _play(session, first, {"thought": "混んでいる", "action": "辺りを見回す", "speech": "さて"})
    _play(session, second, {"action": "笑う"})

    assert _ids(session.clear(second)) == [second, third]
    assert _ids(session.load().records) == [first]
    assert not (session.dir / "answers" / f"{second}.json").exists()
    # 起こし直した人物役は、残った自分の手番だけを読む(時刻とほかの人物の行は入らない)
    assert session.played(TARO) == [{
        "id": first, "seen": [], "request": "市に着いた", "beats": [
            {"type": "thought", "value": "混んでいる"}, {"type": "action", "value": "辺りを見回す"}, {"type": "speech", "value": "さて"}]}]
    assert session.played(HANAKO) == []
    with pytest.raises(ValueError, match="セッションの行でない"):
        session.clear(third)


def test_simultaneous_turns_open_together():
    session = _staged()
    taro_turn, hanako_turn = _ids(session.add({"witness_ids": [TARO, HANAKO], "simultaneous": True, "turns": [
        {"character_id": TARO, "range": "梁を押さえる"}, {"character_id": HANAKO, "range": "男を引き出す"}]}))
    [taro_next] = _ids(session.add({"witness_ids": [HANAKO], "turns": [{"character_id": TARO, "range": "次の一手"}]}))

    # 組の手番は、前の人物の一手を待たずに一度に番が開く。組でない次の手番は、組が埋まるまで待つ
    assert session.turn(HANAKO)["record"]["id"] == hanako_turn
    _play(session, hanako_turn, {"action": "男の脇を抱える"})
    assert session.turn(TARO)["record"]["id"] == taro_turn
    # 同じ組のほかの人物の一手は、同時に動いたので届かない
    assert session.turn(TARO)["record"]["seen"] == []
    _play(session, taro_turn, {"action": "灯りで梁を押さえる"})
    # 組の一手は、次の自分の番で届く
    assert session.turn(TARO)["record"] == {"id": taro_next, "seen": ["テスト花子: 男の脇を抱える"], "request": "次の一手"}
    assert [record.simultaneous for record in session.load().records] == [False, True, False]
    # 設定と照らす語の元は一手だけ(プロットから写した行動・言う中身と幅は、プロットからもう挙げている)
    assert session.text() == "灯りで梁を押さえる\n男の脇を抱える"


def test_write_file_keeps_the_whole_result(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(episode_session, "OUT_DIR", tmp_path)
    result = {"a": "長" * 50000}
    written = episode_session.write_file(result, "knowledge-e1-c2")
    # 標準出力にはパスだけを出し、中身は全部ファイルにある
    assert written["file"] == str(tmp_path / "knowledge-e1-c2.json")
    assert json.loads((tmp_path / "knowledge-e1-c2.json").read_text(encoding="utf-8")) == result


def test_knowledge_for_starting_brings_the_style_and_the_played_turns(world):
    taro, hanako = world.character_ids
    session = SessionStore(world.episode_id)
    episode_session.stage(session)
    starting = episode_session.argparse.Namespace(character=taro, episode=world.episode_id, time=None, with_style=True,
                                                  with_played=True)
    result = episode_session.knowledge(starting)
    assert isinstance(result["書き方"], str)
    # まだ動いていなければ、自分の手番の欄を入れない
    assert "自分がもう動いた手番" not in result

    [turn] = session.add({"witness_ids": [], "turns": [{"character_id": taro, "range": "市に着いた"}]})
    _play(session, turn.id, {"action": "見回す"})
    assert [row["id"] for row in episode_session.knowledge(starting)["自分がもう動いた手番"]] == [turn.id]
    # 日をまたいで読み直すときは、データだけを読む
    rereading = episode_session.argparse.Namespace(character=taro, episode=world.episode_id, time=None, with_style=False,
                                                   with_played=False)
    assert {"書き方", "自分がもう動いた手番"}.isdisjoint(episode_session.knowledge(rereading))


def test_turn_commands_do_not_load_sqlalchemy():
    # このテストのプロセスはもう sqlalchemy を読んでいるので、別のプロセスで確かめる
    import subprocess
    import sys
    code = "import sys, tool.episode_session; sys.exit('sqlalchemy' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def _off_stage_acquaintance(shown, world) -> int:
    """太郎・花子と関係はあるが、話に出ない人物。"""
    taro, hanako = world.character_ids
    other = shown(CommitCharacter(CharacterCreateForm(name="テスト次郎", text="次郎の芯", plot="次郎の先", start="1170/01/01")))
    for character_id in (taro, hanako):
        shown(CommitCharacterRelation(CharacterRelationCreateForm(
            character_1_id=character_id, character_2_id=other["id"], relation="遠い親戚", start="1180/01/01")))
    return other["id"]


def test_read_knowledge_tells_only_the_people_in_the_scene(shown, world):
    _off_stage_acquaintance(shown, world)

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=world.character_ids[0]))

    # 話に出ない人物は、関係の名前と間柄だけ。外見・芯・来歴は渡さない
    assert [character["名前"] for character in result["知っている人物"]] == ["テスト花子"]
    assert "テスト次郎" in [relation["誰へ"] for relation in result["関係"]]
    # 話を渡さないときは、関係のある人物すべて
    by_time = shown(ReadKnowledge(character_id=world.character_ids[0], time="1200/04/01"))
    assert [character["名前"] for character in by_time["知っている人物"]] == ["テスト花子", "テスト次郎"]


def test_read_episode_brief_recent_histories(shown, world, mock_ai):
    _, hanako = world.character_ids
    shown(UpdateCharacter(CharacterUpdateForm(id=hanako, histories=[
        CharacterHistoryRow(start=1180, kind="持ち物", description="母の形見の指輪"),
        *(CharacterHistoryRow(start=1190 + year, description=f"出来事{year}") for year in range(7))])))
    _dress(shown, hanako)

    result = shown(ReadEpisodeBrief(episode_id=world.episode_id))

    hanako_row = _member(result["この話"]["登場人物"], hanako)
    # 出来事の行は新しいほうから決まった数だけ、種別の付いた行は古くても効いていれば渡す
    limit = constants.EPISODE_BRIEF_HISTORY_LIMIT
    assert [row["来歴"] for row in hanako_row["来歴(古い順)"]] == [
        "母の形見の指輪", *(f"出来事{year}" for year in range(7 - limit, 7))]
    # 装いは身に着けている物ごとの今の姿で渡し、スキルには入れない
    assert hanako_row["装い"] == ["腰に木剣", "灰色の外套"]
    assert hanako_row["スキル"] == []


def test_read_episode_brief_ideas_by_name_only(shown, world, mock_ai, monkeypatch):
    other = shown(CommitIdea(IdeaCreateForm(name="都の灯台", kind="施設", text="テスト術で灯す台", histories=[
        IdeaHistoryRow(location_id=world.location_id, start="1150/01/01", name="都の灯台")])))

    def generate(prompt, output, *args, **kwargs):
        if output is IdeaDraftsByAI:
            return output(ideas=[IdeaDraftByAI(keyword="テスト術", description="灯をともす術", kind="技術")])
        return mock_ai.generate(prompt, output, *args, **kwargs)
    monkeypatch.setattr(ai_client, "generate", generate)

    ideas = {idea["アイデアid"] for idea in shown(ReadEpisodeBrief(episode_id=world.episode_id))["この話"]["設定"]}

    # 語が説明の文にだけ出るアイデアは、語の指す事柄と別物のことが多いので渡さない
    assert world.idea_id in ideas
    assert other["id"] not in ideas


def test_read_episode_casting_without_episodes(shown, world, mock_ai, monkeypatch):
    other = _off_stage_acquaintance(shown, world)
    asked = []
    monkeypatch.setattr(ai_client, "generate", lambda *args, **kwargs: asked.append(args))

    result = shown(ReadEpisodeCasting(episode_id=world.episode_id))

    # AI を呼ばず、関わった話は人物ごとの入口で読む。語り部には筋書きも来歴も渡さない
    assert asked == []
    taro_row = _member(result["登場人物"], world.character_ids[0])
    assert not {"関わった話(古い順)", "筋書き", "来歴(古い順)"} & set(taro_row)
    # 候補は結ぶかを決める名前と人物像だけ
    assert _member(result["登場人物の候補"], other) == {"人物id": other, "名前": "テスト次郎", "種別": "人物", "年齢": 30, "人物像": "次郎の芯"}


def test_read_cast_episodes_texts_only_latest_per_character(shown, world, monkeypatch):
    taro, hanako = world.character_ids
    monkeypatch.setattr(constants, "EPISODE_RECENT_APPEARANCE_COUNT", 2)
    with get_env_session() as s:
        for month, members in [("01", [taro]), ("02", [taro, hanako]), ("03", [taro])]:
            episode_with_plot(s, world.story_id, f"{month}月の話", f"{month}月のプロット",
                              character_ids=[member for member in members if member != hanako],
                              mentioned_ids=[member for member in members if member == hanako],
                              main_text=f"{month}月の本文。", start=f"1200/{month}/01 12:00:00")
        s.commit()

    result = shown(ReadCastEpisodes(episode_id=world.episode_id, character_ids=[taro, hanako]))

    # 人物ごとの直近の話を話ごとにまとめて古い順。本文は人物ごとの一番新しい話にだけ付き、プロットは返さない
    assert [(row["題"], row["登場"], row["名前だけ"], row["本文"]) for row in result] == [
        ("02月の話", ["テスト太郎"], ["テスト花子"], "02月の本文。"),
        ("03月の話", ["テスト太郎"], [], "03月の本文。"),
    ]
    assert "プロット" not in str(result)


def test_read_episode_brief_without_lower_ideas_and_summaries(shown, world, mock_ai, monkeypatch):
    asked = []

    def generate(prompt, output, *args, **kwargs):
        asked.append(output)
        if output is IdeaDraftsByAI:
            return output(ideas=[IdeaDraftByAI(keyword="テスト魔導", description="都の技術",
                                               kind="技術")])
        return mock_ai.generate(prompt, output, *args, **kwargs)
    monkeypatch.setattr(ai_client, "generate", generate)

    result = shown(ReadEpisodeBrief(episode_id=world.episode_id))

    # 当たった設定に下位(テスト魔導炉)は付けない
    idea_ids = [idea["アイデアid"] for idea in result["この話"]["設定"]]
    assert world.idea_id in idea_ids and world.child_idea_id not in idea_ids
    # 前の話の概要は渡さない(語を挙げるのにだけ AI を呼ぶ)
    assert set(asked) == {IdeaDraftsByAI}
    assert "前の話の概要(古い順)" not in result


def test_read_knowledge_drops_the_histories_with_people_off_stage(shown, world):
    taro, _ = world.character_ids
    other = shown(CommitCharacter(CharacterCreateForm(name="テスト次郎", text="次郎の芯", start="1170/01/01")))
    shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=taro, character_2_id=other["id"], relation="遠い親戚", start="1180/01/01",
        histories=[CharacterRelationHistoryRow(start=1190, description="法事で会う")])))
    shown(UpdateCharacterRelation(CharacterRelationUpdateForm(id=world.relation_id, histories=[
        CharacterRelationHistoryRow(start=1195, description="市で再会する")])))

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    # 読み方は材料の頭に一度だけ付く(人物役の定義に置かない)
    assert next(iter(result)) == "材料の読み方"
    # その場にいない相手との関係は、知り合いの印(名前・間柄)だけを残し、来歴を落とす
    relations = {row["誰へ"]: row for row in result["関係"]}
    assert "来歴(古い順)" not in relations["テスト次郎"]
    assert relations["テスト花子"]["来歴(古い順)"] == ["5年前、市で再会する"]


def test_beats_and_the_reply():
    session = _staged()
    [turn] = session.add({"witness_ids": [HANAKO], "turns": [{
        "character_id": TARO, "sense": "花子が背を向けた", "range": "呼び止めるまで",
        "want": [{"type": "speech", "value": "待てと呼び止める"}, {"type": "action", "value": "花子の袖をつかむ"}]}]})
    # 人物役には見出しの無い一続きの文で渡る(作者の意図として読ませない)
    record = session.turn(TARO)["record"]
    assert record["request"] == "花子が背を向けた\n待てと呼び止める\n花子の袖をつかむ\n呼び止めるまで"

    beats = [{"type": "action", "value": "一歩出る"}, {"type": "speech", "value": "おい"},
             {"type": "action", "value": "手を伸ばしかけて止める"}, {"type": "speech", "value": "……待て"}]
    with pytest.raises(ValueError, match="type"):
        session.answer(turn.id, [{"type": "gesture", "value": "x"}], None)

    _, reply = session.answer(turn.id, beats, "引き留める")

    # 行動とセリフは起きた順に一続きで見せる
    assert reply == f"終わった {turn.id}: 一歩出る「おい」手を伸ばしかけて止める「……待て」 → 語り部"
    assert [speech["speech"] for speech in session.speeches()] == ["おい", "……待て"]


def test_a_move_aimed_at_someone_passes_the_turn_to_them():
    session = _staged()
    [taro_turn] = session.add({"witness_ids": [HANAKO, STRANGER], "turns": [
        {"character_id": TARO, "range": "声をかける", "seen_as": "若い男"}]})
    [stranger_turn] = session.add({"witness_ids": [TARO, HANAKO], "turns": [
        {"character_id": STRANGER, "range": "見ている", "seen_as": "背の高い女"}]})
    session.answer(taro_turn.id, [{"type": "action", "value": "会釈する"}], None)
    # 一手を向けた相手の番の行が足され、見聞きする人物は一手を入れた人物とその場の人物になる
    _, reply = session.answer(stranger_turn.id, [{"type": "speech", "value": "どうも"}], None, to="若い男")
    taro_next = session.load().records[-1]
    assert reply == f"終わった {stranger_turn.id}: 「どうも」 → 番: テスト太郎(行 {taro_next.id})"
    assert (taro_next.character_id, taro_next.witnesses) == (TARO, [STRANGER, HANAKO])
    assert taro_next.shown_as == {STRANGER: "若い男", HANAKO: "テスト太郎"}
    assert session.turn(TARO)["record"] == {"id": taro_next.id, "seen": ["背の高い女: 「どうも」"], "request": "この場での一手"}

    # 語り部を名指すか、名指さなければ、番は語り部に戻る
    _, reply = session.answer(taro_next.id, [{"type": "action", "value": "うなずく"}], None, to="語り部")
    assert reply == f"終わった {taro_next.id}: うなずく → 語り部"
    assert session.load().records[-1].id == taro_next.id


def test_a_move_aimed_at_an_unknown_name_returns_to_the_narrator():
    session = _staged()
    # 語りにだけ出た初対面の相手は、まだ呼び名が決まっていない
    [_, turn] = session.add({"narration": "背の高い女が立っている", "witness_ids": [STRANGER], "turns": [
        {"character_id": TARO, "range": "声をかける", "seen_as": "若い男"}]})

    record, reply = session.answer(turn.id, [{"type": "speech", "value": "おい"}], None, to="背の高い女")

    assert record.answer is not None
    assert reply == f"終わった {turn.id}: 「おい」 → 語り部"
    assert session.load().records[-1].id == turn.id


def test_narration_reaches_an_actor_who_is_alone():
    session = _staged()
    with pytest.raises(ValueError, match="witness_ids"):
        session.add({"narration": "鐘が鳴った", "witness_ids": [], "time": "1200/04/01 12:30", "turns": []})

    session.add({"narration": "鐘が鳴った", "witness_ids": [], "turns": [{"character_id": TARO, "range": "一手"}]})

    assert session.turn(TARO)["record"]["seen"] == ["鐘が鳴った"]


def test_a_simultaneous_move_returns_to_the_narrator_even_when_answered_last():
    session = _staged()
    taro_turn, hanako_turn = _ids(session.add({"witness_ids": [TARO, HANAKO], "simultaneous": True, "turns": [
        {"character_id": TARO, "range": "梁を押さえる"}, {"character_id": HANAKO, "range": "男を引き出す"}]}))
    session.answer(hanako_turn, [{"type": "action", "value": "男の脇を抱える"}], None)
    # 組の残りの一人になっても、組の手番は番を渡さずに語り部へ返す
    _, reply = session.answer(taro_turn, [{"type": "speech", "value": "引け"}], None, to="テスト花子")
    assert reply == f"終わった {taro_turn}: 「引け」 → 語り部"
    assert session.load().records[-1].id == hanako_turn


def test_want_speech_is_the_gist_not_the_words():
    session = _staged()
    with pytest.raises(ValueError, match="言う中身で書く"):
        session.add({"witness_ids": [], "turns": [{"character_id": TARO, "want": [{"type": "speech", "value": "「待て」"}]}]})


def test_shown_beats_joins_actions_and_hides_thoughts():
    assert store.shown_beats([{"type": "thought", "value": "寒い"}, {"type": "action", "value": "襟を立てる"},
                              {"type": "action", "value": "歩き出す"}, {"type": "speech", "value": "行くか"}]) == \
        "襟を立てる、歩き出す「行くか」"


def test_strangers_see_a_look_until_they_introduce_themselves():
    session = _staged()
    turn = {"character_id": STRANGER, "range": "声をかける"}
    with pytest.raises(ValueError, match="seen_as"):
        session.add({"witness_ids": [TARO], "turns": [turn]})
    [first] = session.add({"witness_ids": [TARO], "turns": [{**turn, "seen_as": "背の高い女"}]})
    session.answer(first.id, [{"type": "speech", "value": "道を聞きたい"}], None)
    [taro_turn] = session.add({"witness_ids": [STRANGER], "turns": [
        {"character_id": TARO, "range": "答える", "seen_as": "若い男"}]})
    # 知り合いでない相手の一手は、見た目の呼び名で届く
    assert session.turn(TARO)["record"]["seen"] == ["背の高い女: 「道を聞きたい」"]
    session.answer(taro_turn.id, [{"type": "speech", "value": "太郎だ。どこへ"}], None)

    # 名乗り合ったら、この行から後は名前で届く
    [named] = session.add({"witness_ids": [TARO], "introduce": [[TARO, STRANGER]],
                           "turns": [{"character_id": STRANGER, "range": "名乗る"}]})
    assert session.turn(STRANGER)["record"]["seen"] == ["若い男: 「太郎だ。どこへ」"]
    session.answer(named.id, [{"type": "speech", "value": "見知らぬ人よ"}], None)
    [taro_next] = _ids(session.add({"witness_ids": [], "turns": [{"character_id": TARO, "range": "次"}]}))
    assert session.turn(TARO)["record"] == {"id": taro_next, "seen": ["見知らぬ人: 「見知らぬ人よ」"], "request": "次"}


def test_said_rows_are_moves_already_made():
    session = _staged()
    said, hanako_turn = _ids(session.add({"witness_ids": [HANAKO, TARO], "turns": [
        {"character_id": TARO, "said": [{"type": "action", "value": "戸を開ける"}, {"type": "speech", "value": "ただいま"}],
         "witness_ids": [HANAKO]},
        {"character_id": HANAKO, "range": "迎える"}]}))

    # 作者の書いた言動は、一手の入った行になり、番を開かずにほかの人物へ届く
    assert session.turn(TARO)["status"] == "waiting"
    assert session.turn(HANAKO)["record"] == {"id": hanako_turn, "seen": ["テスト太郎: 戸を開ける「ただいま」"], "request": "迎える"}
    assert [speech["speech"] for speech in session.speeches()] == ["ただいま"]
    with pytest.raises(ValueError, match="want を付けない"):
        session.add({"witness_ids": [], "turns": [{"character_id": TARO, "said": [{"type": "action", "value": "座る"}],
                                                   "want": [{"type": "action", "value": "座る"}]}]})
    assert said == 1


def test_old_session_files_are_refused_and_cleared():
    session = _staged()
    session.add({"witness_ids": [], "turns": [{"character_id": TARO, "range": "一手"}]})
    raw = json.loads((session.dir / "session.json").read_text(encoding="utf-8"))
    (session.dir / "session.json").write_text(json.dumps({**raw, "version": 1}), encoding="utf-8")

    with pytest.raises(ValueError, match="clear"):
        session.load()
    # 全部を消すときは読まずに消し、行の id は使い直さない
    assert session.clear() == []
    assert session.load().records == [] and session.load().next_id == 2


def test_speech_check_lists_the_lines_missing_from_the_prose(tmp_path):
    session = _staged()
    [turn] = session.add({"witness_ids": [], "turns": [{"character_id": TARO, "range": "一手"}]})
    session.answer(turn.id, [{"type": "speech", "value": "よう、 花子"}, {"type": "speech", "value": "元気か"}], None)
    prose = tmp_path / "prose.txt"
    prose.write_text("太郎は手を挙げた。\n「よう、｜花子《はなこ》」\n", encoding="utf-8")

    # 空白・改行・ルビは見ずに、字句のまま載っているかだけを見る
    assert episode_session.speech_check(session, str(prose)) == {
        "checked": 2, "missing": [{"id": turn.id, "character": "テスト太郎", "speech": "元気か"}]}


def test_close_without_an_outcome_gives_the_fields_and_the_styles(monkeypatch: pytest.MonkeyPatch):
    asked = []

    def call(name, payload):
        asked.append((name, payload))
        return {"text": f"{payload['writing_style']['scope']}の行"}
    monkeypatch.setattr(episode_session, "call", call)

    result = episode_session.close(episode_session.argparse.Namespace(episode=1, character=TARO, outcome=None))

    assert set(result) == {"差分の欄", "来歴の書き方", "関係の書き方"}
    # 全体の行は起動のときに読んでいるので、範囲の行だけを読む
    assert all(payload["writing_style"]["with_common"] is False for _, payload in asked)


def test_as_text_writes_headings_and_values():
    assert episode_session.as_text({"自分": {"名前": "太郎", "来歴": ["市に来る", "店を継ぐ"], "ミーム": None},
                                    "メモ": "一行目\n二行目"}) == (
        "自分:\n  名前: 太郎\n  来歴:\n    - 市に来る\n    - 店を継ぐ\n  ミーム: なし\nメモ: 一行目\n  二行目")
