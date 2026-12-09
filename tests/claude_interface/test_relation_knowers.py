"""関係の行を知る相手(`character_relation_knower`)。関係は character_1 本人と知る相手だけが知る。"""
from data_access_logic.character.add_knower import AddKnower
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.commit_character_relation import CommitCharacterRelation
from data_access_logic.character.delete_character import DeleteCharacter
from data_access_logic.character.form import CharacterCreateForm, CharacterRelationCreateForm
from data_access_logic.character.read_knowledge import ReadKnowledge
from data_access_logic.knowers import KnowerRow


def _relation_names(knowledge: dict) -> list[str]:
    return [relation["関係"] for relation in knowledge["関係"]]


def _known_names(knowledge: dict) -> list[str]:
    return [character["名前"] for character in knowledge["知っている人物"]]


def test_relation_is_known_only_by_character_1_and_knowers(shown, world):
    taro, hanako = world.character_ids
    jiro = shown(CommitCharacter(CharacterCreateForm(name="テスト次郎", text="テスト次郎の説明")))["id"]
    # 次郎の片思いは、次郎だけが知る
    crush = shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=jiro, character_2_id=hanako, relation="テスト片思い", text="ひそかに想っている",
        start="1180/01/01")))
    assert crush["knowers"] == []

    assert "テスト片思い" in _relation_names(shown(ReadKnowledge(character_id=jiro, time="1200/04/01")))
    unaware = shown(ReadKnowledge(character_id=hanako, time="1200/04/01"))
    assert "テスト片思い" not in _relation_names(unaware)
    # 相手からの行しか無い相手は、知っている人物に入らない
    assert "テスト次郎" not in _known_names(unaware)

    # 花子が知ったあとからは、花子にも渡る。知る前の時刻には渡らない
    shown(AddKnower(table="character_relation", row_id=crush["id"],
                    knower=KnowerRow(knower_id=hanako, start="1195/01/01")))
    aware = shown(ReadKnowledge(character_id=hanako, time="1200/04/01"))
    assert "テスト片思い" in _relation_names(aware)
    assert "テスト次郎" in _known_names(aware)
    assert "テスト片思い" not in _relation_names(shown(ReadKnowledge(character_id=hanako, time="1190/01/01")))

    # 知る相手に入っていない第三者には渡らない
    assert "テスト片思い" not in _relation_names(shown(ReadKnowledge(character_id=taro, time="1200/04/01")))


def test_relation_knowers_given_when_committing(shown, world):
    taro, hanako = world.character_ids
    rival = shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=hanako, character_2_id=taro, relation="テスト好敵手", start="1180/01/01",
        knowers=[KnowerRow(knower_id=taro, start="1180/01/01")])))
    assert [knower["knower_id"] for knower in rival["knowers"]] == [taro]
    assert "テスト好敵手" in _relation_names(shown(ReadKnowledge(character_id=taro, time="1200/04/01")))


def test_deleting_character_removes_relation_knowers(shown, world):
    taro, hanako = world.character_ids
    jiro = shown(CommitCharacter(CharacterCreateForm(name="テスト次郎", text="テスト次郎の説明")))["id"]
    shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=taro, character_2_id=hanako, relation="テスト噂", start="1180/01/01",
        knowers=[KnowerRow(knower_id=jiro, start="1180/01/01")])))
    shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=jiro, character_2_id=taro, relation="テスト兄貴分", start="1180/01/01",
        knowers=[KnowerRow(knower_id=hanako, start="1180/01/01")])))

    shown(DeleteCharacter(character_id=jiro))

    relations = _relation_names(shown(ReadKnowledge(character_id=taro, time="1200/04/01")))
    assert "テスト噂" in relations
    assert "テスト兄貴分" not in relations
