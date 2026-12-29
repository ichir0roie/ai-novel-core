"""もう終わった関係(「昔の関係」)。その場にいる相手か、プロットに名前の出る相手の分だけ渡し、ほかは名前で引く。"""
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.commit_character_relation import CommitCharacterRelation
from data_access_logic.character.form import CharacterCreateForm, CharacterRelationCreateForm, CharacterRelationUpdateForm
from data_access_logic.character.read_knowledge import ReadKnowledge
from data_access_logic.character.read_known_ideas import ReadKnownIdeas
from data_access_logic.character.record import CharacterRelationHistoryRow
from data_access_logic.character.update_character_relation import UpdateCharacterRelation
from data_access_logic.episode_session.read_stage import ReadStage
from db.schema import Episode, get_env_session


def _past_partner(shown, character_id: int, name: str, called: str | None = None) -> None:
    partner = shown(CommitCharacter(CharacterCreateForm(name=name, text=f"{name}の説明")))
    shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=character_id, character_2_id=partner["id"], relation="昔の雇い主", called=called, text="船で雇われた",
        start="1180/01/01", end="1190/01/01",
        histories=[CharacterRelationHistoryRow(start="1185/01/01", description="給金でもめた")])))


def _partners(relations: list[dict]) -> list[str]:
    return [relation["誰へ"] for relation in relations]


def _set_plot(world, text: str) -> None:
    with get_env_session() as s:
        s.get_one(Episode, world.episode_id).plot.text = text
        s.commit()


def test_past_relation_named_in_the_plot(shown, world):
    taro, _ = world.character_ids
    _past_partner(shown, taro, "テスト船主")
    _past_partner(shown, taro, "テスト網元")
    _set_plot(world, "テスト船主の噂を聞く")

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    # 続いている関係には混ぜず、プロットに名前の出ない相手は渡さない
    assert _partners(result["関係"]) == ["テスト花子"]
    assert result["昔の関係"] == [{
        "誰から": "テスト太郎", "誰へ": "テスト船主", "関係": "昔の雇い主", "説明": "船で雇われた", "いつ終わった": "10年前",
        "来歴(古い順)": ["15年前、給金でもめた"]}]
    # 場にいない昔の相手の外見・芯は渡さない
    assert [character["名前"] for character in result["知っている人物"]] == ["テスト花子"]


def test_past_relation_is_found_by_name(shown, world):
    taro, hanako = world.character_ids
    _past_partner(shown, taro, "テスト船主")
    _past_partner(shown, taro, "テスト影の頭", called="テスト隣の旦那")

    words = ["テスト船主", "テスト隣の旦那", "テスト影の頭"]
    owner, alias, true_name = shown(ReadKnownIdeas(episode_id=world.episode_id, character_id=taro, words=words))
    others = shown(ReadKnownIdeas(episode_id=world.episode_id, character_id=hanako, words=words))
    by_time = shown(ReadKnowledge(character_id=taro, time="1200/04/01"))
    before_end = shown(ReadKnowledge(character_id=taro, time="1189/04/01"))

    assert _partners(owner["昔の関係"]) == ["テスト船主"]
    # 呼び名でしか知らなかった相手は、呼び名でだけ引け、本当の名前は渡さない
    assert _partners(alias["昔の関係"]) == ["テスト隣の旦那"]
    assert true_name["昔の関係"] == []
    # ほかの人物の昔の関係は引けない
    assert all(word["昔の関係"] == [] for word in others)
    # 話を渡さないときは名前で引かせる。終わる前の時刻なら、続いている関係
    assert by_time["昔の関係"] == []
    assert "テスト船主" in _partners(before_end["関係"])


def test_past_partner_in_the_scene_is_still_an_acquaintance(shown, world):
    taro, hanako = world.character_ids
    shown(UpdateCharacterRelation(CharacterRelationUpdateForm(id=world.relation_id, end="1199/01/01")))

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))
    stage = shown(ReadStage(episode_id=world.episode_id))

    assert result["関係"] == []
    assert _partners(result["昔の関係"]) == ["テスト花子"]
    assert [character["名前"] for character in result["知っている人物"]] == ["テスト花子"]
    # 語り部には知り合いとして渡るので、一手は名前で届く
    assert stage["知り合い"] == [{"人物id": [taro, hanako], "誰から": "テスト太郎", "誰へ": "テスト花子", "関係": "幼なじみ",
                              "昔の関係": True}]


def test_name_learned_later_replaces_the_old_called_name(shown, world):
    taro, hanako = world.character_ids
    shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=taro, character_2_id=hanako, relation="通りの子", called="テスト赤毛", text="名前を知らない子",
        start="1172/01/01", end="1175/01/01")))

    result = shown(ReadKnowledge(episode_id=world.episode_id, character_id=taro))

    assert [(relation["誰へ"], relation["関係"]) for relation in result["昔の関係"]] == [("テスト花子", "通りの子")]
    # 今は名前を知っているので、昔の呼び名があっても知っている人物から外さない
    assert [character["名前"] for character in result["知っている人物"]] == ["テスト花子"]
