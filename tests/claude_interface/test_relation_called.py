"""呼び名(`called`)で知る関係。呼び名でしか知らない相手は、本当の名前・芯を人物役に渡さない。"""
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.commit_character_relation import CommitCharacterRelation
from data_access_logic.character.form import CharacterCreateForm, CharacterRelationCreateForm
from data_access_logic.character.read_knowledge import ReadKnowledge


def test_called_relation_hides_true_name(shown, world):
    taro, hanako = world.character_ids
    org = shown(CommitCharacter(CharacterCreateForm(name="テスト影の組", kind="組織", text="テスト影の組の裏の稼ぎ")))
    shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=taro, character_2_id=org["id"], relation="噂に聞く", called="テスト互助の組",
        text="病人にスープを出す年寄りたちの寄り合い", start="1180/01/01")))
    # 相手から見た関係の行も、呼び名でしか知らない人物には渡さない
    shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=org["id"], character_2_id=taro, relation="見張る相手", text="テスト影の組が見張っている",
        start="1180/01/01")))
    member = shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=hanako, character_2_id=org["id"], relation="テスト位", start="1180/01/01")))
    assert member["called"] is None

    knowledge = shown(ReadKnowledge(character_id=taro, time="1200/04/01"))

    text = str(knowledge)
    assert "テスト影の組" not in text
    called = next(relation for relation in knowledge["関係"] if relation["関係"] == "噂に聞く")
    assert (called["誰へ"], called["説明"]) == ("テスト互助の組", "病人にスープを出す年寄りたちの寄り合い")
    assert [character["名前"] for character in knowledge["知っている人物"]] == ["テスト花子"]

    # 本当の名前で知る一員には、芯まで渡る
    inside = shown(ReadKnowledge(character_id=hanako, time="1200/04/01"))
    assert any(character["名前"] == "テスト影の組" and character["人物像"] == "テスト影の組の裏の稼ぎ"
               for character in inside["知っている人物"])
