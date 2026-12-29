"""claude が CLI から `show()` で呼ぶ、人物(`data_access_logic/character/`)の入口。"""
import random

import pytest
from sqlalchemy import select

from data_access_logic import constants
from data_access_logic.character.append_parameter import AppendCharacterParameter
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.commit_character_location import CommitCharacterLocation
from data_access_logic.character.commit_character_relation import CommitCharacterRelation
from data_access_logic.character.create_random_character import CreateRandomCharacter
from data_access_logic.character.delete_character_relation import DeleteCharacterRelation
from data_access_logic.character.delete_parameter import DeleteCharacterParameter
from data_access_logic.character.find_base_characters import FindBaseCharacters
from data_access_logic.character.form import (
    BaseCharacterSearchForm, CharacterCreateForm, CharacterForm, CharacterParameterForm, CharacterLocationCreateForm, CharacterLocationUpdateForm,
    CharacterRelationCreateForm, CharacterRelationUpdateForm, CharacterUpdateForm,
)
from data_access_logic.character.generate_character import GenerateCharacter
from data_access_logic.character import generator, steps as character_steps
from data_access_logic.character.generate_characters import GenerateCharacters
from data_access_logic.character.generator_models import CharacterNameMaterialSerialized, PersonNameDraft
from data_access_logic.character.naming import NameMeanings, PersonNameCandidates, named
from data_access_logic.character.list_character_relations import ListCharacterRelations
from data_access_logic.character.list_characters import ListCharacters
from data_access_logic.character.read_character import ReadCharacter
from data_access_logic.character.read_surroundings import ReadSurroundings
from data_access_logic.character.record import (
    CharacterHistoryRow, CharacterLocationRow, CharacterParameterRow, CharacterRelationHistoryRow,
)
from data_access_logic.character.update_character import UpdateCharacter
from data_access_logic.character.update_character_location import UpdateCharacterLocation
from data_access_logic.character.update_character_relation import UpdateCharacterRelation
from data_access_logic.query.world_creation_query import alive_characters_select
from data_access_logic.story.commit_story import CommitStory
from data_access_logic.story.form import StoryCreateForm
from data_access_logic.world.search_world import SearchWorld
from db.schema import (
    Character, CharacterParameter, CharacterRelation, CharacterRelationHistory, PersonalityLevel, Stamp, get_env_session,
)

_LEVELS = {
    "sincerity": PersonalityLevel.HIGH, "curiosity": PersonalityLevel.LOW, "proactivity": PersonalityLevel.MUST,
    "cooperativeness": PersonalityLevel.NONE, "sociability": PersonalityLevel.NORMAL,
    "emotional_expression": PersonalityLevel.HIGH, "self_esteem": PersonalityLevel.LOW,
    "self_efficacy": PersonalityLevel.NORMAL, "stress_resilience": PersonalityLevel.HIGH,
    "flexibility_of_values": PersonalityLevel.LOW, "sensitivity": PersonalityLevel.MUST,
    "imagination": PersonalityLevel.NORMAL,
}


def _parameter_row() -> CharacterParameterRow:
    return CharacterParameterRow(
        family_name="北原", sex="女", height=158.0, build="小柄", first_person="あたし",
        second_person="あんた", third_person="あいつ", tone="砕けた", dialect="西の訛り", **_LEVELS)


def test_commit_character(shown, world):
    result = shown(CommitCharacter(CharacterCreateForm(
        name="北原ミツ", text="市の香辛料売り", kind="人物", main_character=True,
        location_id=world.location_id, start="1180/05/06", end="1250/01/01",
        parameters=[_parameter_row()],
        histories=[CharacterHistoryRow(start=1195, description="市で店を開く")])))

    assert result["name"] == "北原ミツ"
    assert result["text"] == "市の香辛料売り"
    assert result["main_character"] is True
    assert result["start"] == "1180/05/06 00:00:00"
    assert result["end"] == "1250/01/01 00:00:00"
    assert result["parameters"][0]["family_name"] == "北原"
    assert result["parameters"][0]["imagination"] == "並"
    assert [{key: value for key, value in row.items() if key != "id"} for row in result["locations"]] == [
        {"location_id": world.location_id, "start": "1180/05/06 00:00:00", "end": "1250/01/01 00:00:00"}]
    assert isinstance(result["locations"][0]["id"], int)
    assert result["histories"][0]["description"] == "市で店を開く"


def test_commit_character_location(shown, world):
    result = shown(CommitCharacterLocation(CharacterLocationCreateForm(
        character_id=world.character_ids[0], location_id=world.neighbor_id, start="1201/01/01", end="1202/01/01")))

    assert result["character_id"] == world.character_ids[0]
    assert result["location_id"] == world.neighbor_id
    assert (result["start"], result["end"]) == ("1201/01/01 00:00:00", "1202/01/01 00:00:00")


def test_commit_character_relation(shown, world):
    result = shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=world.character_ids[1], character_2_id=world.character_ids[0], relation="商売敵",
        text="市で客を取り合う", start="1200/04/01", end="1210/01/01",
        histories=[CharacterRelationHistoryRow(start=1205, description="値下げで競り合う")])))

    assert (result["character_1_id"], result["character_2_id"]) == (world.character_ids[1], world.character_ids[0])
    assert result["relation"] == "商売敵"
    assert result["text"] == "市で客を取り合う"
    assert (result["start"], result["end"]) == ("1200/04/01 00:00:00", "1210/01/01 00:00:00")
    assert [{key: value for key, value in row.items() if key != "id"} for row in result["histories"]] == [
        {"start": "1205/01/01 00:00:00", "description": "値下げで競り合う"}]


def test_delete_character_relation(shown, world):
    relation = shown(CommitCharacterRelation(CharacterRelationCreateForm(
        character_1_id=world.character_ids[0], character_2_id=world.character_ids[1], relation="消す仲",
        histories=[CharacterRelationHistoryRow(start=1205, description="出会う")])))

    deleted = shown(DeleteCharacterRelation(relation["id"]))

    assert (deleted["id"], deleted["relation"]) == (relation["id"], "消す仲")
    with get_env_session() as s:
        assert s.get(CharacterRelation, relation["id"]) is None
        assert s.scalars(select(CharacterRelationHistory).where(
            CharacterRelationHistory.character_relation_id == relation["id"])).all() == []


def test_later_parameter_rows_change_the_looks_but_not_the_birth(shown, world):
    character_id = shown(CommitCharacter(CharacterCreateForm(
        name="姿の変わる人", start="1180/05/06",
        parameters=[CharacterParameterRow(appearance="髪が黒い", build="小柄")])))["id"]
    # 書き足した行の時刻が誕生より前でも、誕生は動かない
    earlier = shown(AppendCharacterParameter(character_id, CharacterParameterRow(start="1170/01/01", tone="早口")))
    shown(AppendCharacterParameter(character_id, CharacterParameterRow(start="1230/01/01", appearance="髪が白い")))

    def at(time: str | None) -> tuple:
        sheet = shown(ReadCharacter(character_id=character_id, time=time))
        return sheet["start"], sheet["appearance"], sheet["build"]

    born = "1180/05/06 00:00:00"
    assert at("1200/01/01") == (born, "髪が黒い", "小柄")
    # 決めていない欄は前の行の値のまま
    assert at("1240/01/01") == (born, "髪が白い", "小柄")
    # 時刻を渡さなければ、生まれたときの値
    assert at(None) == (born, "髪が黒い", "小柄")
    shown(DeleteCharacterParameter(earlier["id"]))
    assert at("1200/01/01")[0] == born
    found = shown(SearchWorld(words=["髪が白い"], limit_per_table=10**6))["hits"]
    assert ("character", character_id) in [(hit["table"], hit["id"]) for hit in found]


def test_birth_and_looks_not_yet_moved_are_read_from_the_old_places(shown, world):
    """誕生と外見を新しい列に写し終わるまでの読み方(前の置き場は、一番早い行の start と `character.appearance`)。"""
    with get_env_session() as s:
        character = Character(name="写す前の人", text="", kind="人物", appearance="髪が黒い",
                              parameters=[CharacterParameter(start="1180/05/06", sex="女"),
                                          CharacterParameter(start="1230/01/01", build="小柄")])
        s.add(character)
        s.commit()
        character_id = character.id
        alive = {time: character_id in s.scalars(
            alive_characters_select(Stamp.parse(time)).with_only_columns(Character.id)).all()
            for time in ("1170/01/01", "1200/01/01")}

    assert alive == {"1170/01/01": False, "1200/01/01": True}
    sheet = shown(ReadCharacter(character_id=character_id, time="1200/01/01"))
    assert (sheet["start"], sheet["appearance"], sheet["build"]) == ("1180/05/06 00:00:00", "髪が黒い", None)


def test_create_random_character(shown):
    result = shown(CreateRandomCharacter(name="乱数の人", text="乱数で作った人", main_character=True))

    assert result["name"] == "乱数の人"
    assert result["text"] == "乱数で作った人"
    assert result["main_character"] is True
    # 返した形のまま確定する入口の引数に渡せる
    CharacterCreateForm.model_validate(result)


def test_generate_character(shown, world, mock_ai):
    result = shown(GenerateCharacter(
        character=CharacterForm(
            name="生成の人", text="市に流れ着いた楽師", kind="人物", main_character=True, start="1180/01/01",
            end="1260/01/01", location_id=world.location_id,
            parameters=[CharacterParameterForm(
                family_name="南条", sex="男", build="大柄", first_person="俺", second_person="お前",
                third_person="奴", tone="荒い", dialect="港言葉", **_LEVELS)]),
        time="1200/04/01", seed=1))

    assert result["main_character"] is True
    assert result["locations"][0]["location_id"] == world.location_id
    parameter = result["parameters"][0]
    assert (parameter["sex"], parameter["build"], parameter["tone"]) == ("男", "大柄", "荒い")
    assert parameter["sincerity"] == "高"
    assert mock_ai.calls


@pytest.mark.parametrize(("name", "reading", "stored"), [("影山", "かげやま", "かげやま"), ("ニーノ", "にーの", None)])
def test_generated_reading_is_kept_only_for_kanji(shown, world, mock_ai, monkeypatch, name, reading, stored):
    monkeypatch.setattr(generator, "named", lambda *_: PersonNameDraft(name=name, reading=reading, family_name=""))

    result = shown(GenerateCharacter(
        character=CharacterForm(kind="人物", location_id=world.location_id), time="1200/04/01", seed=1))

    assert (result["name"], result["reading"]) == (name, stored)


def test_generate_characters(shown, world, mock_ai):
    result = shown(GenerateCharacters(
        location_ids=[world.location_id], time="1200/04/01", count=(2, 2), person=True, seed=2))

    assert len(result) == 2
    assert {row["location_id"] for row in result} == {world.location_id}
    assert mock_ai.calls


def test_generate_characters_stops_at_resident_limit(shown, world, mock_ai, monkeypatch: pytest.MonkeyPatch):
    with get_env_session() as s:
        monkeypatch.setattr(constants, "RESIDENT_LIMITS", {"都市": 1000})
        rooms = character_steps.generation_rooms(s, character_steps.ResidentRoomsForm(
            location_ids=[world.location_id], time=Stamp.parse("1200/04/01")))
        residents = 1000 - rooms[world.location_id]
    monkeypatch.setattr(constants, "RESIDENT_LIMITS", {"都市": residents + 1})

    result = shown(GenerateCharacters(
        location_ids=[world.location_id], time="1200/04/01", count=(3, 3), person=True, seed=2))

    assert len(result) == 1


class _NamingAI:
    def __init__(self, names: list[str], meanings: list[str] | None = None, from_character: list[str] | None = None):
        self.names = names
        self.meanings = meanings or ["灯", "潮", "鉄"]
        self.from_character = from_character or ["櫂", "桟橋"]
        self.prompts: list[tuple[type, str]] = []

    def generate(self, prompt, output, system=None, timeout=None, model=None, effort=None, style_scope=None):
        self.prompts.append((output, prompt))
        if output is NameMeanings:
            return NameMeanings(from_memes=self.meanings, from_character=self.from_character, family=["塩田"])
        return PersonNameCandidates(language="イタリア語", candidates=[
            PersonNameDraft(name=name, reading=name, family_name="") for name in self.names])


def _name_material(avoided_names: list[str], used_names: list[str] | None = None,
                   hint_name: str | None = None) -> CharacterNameMaterialSerialized:
    return CharacterNameMaterialSerialized(kind="人物", text="市の荷運び", age=30, avoided_names=avoided_names,
                                           used_names=used_names or [], hint_name=hint_name)


def _picked_names(names: list[str], material: CharacterNameMaterialSerialized) -> set[str]:
    drafts = [named(_NamingAI(names), random.Random(seed), material, True) for seed in range(30)]
    return {draft.name for draft in drafts if draft is not None}


def test_named_avoids_names_in_the_same_place():
    assert _picked_names(["ジャコモ", "グイド", "ルカ", "ルカ", "エリオ"],
                         _name_material(["ジャコモ", "グイド"])) == {"ルカ", "エリオ"}


def test_named_avoids_resembling_names_in_the_same_place():
    assert _picked_names(["ゼノス", "エリオ", "トーマ"], _name_material(["ゼノ", "とうま"])) == {"エリオ"}


def test_named_prefers_names_unused_in_the_world():
    assert _picked_names(["ルカ", "エリオ"], _name_material([], used_names=["ルカ"])) == {"エリオ"}
    # 世界で使われていない候補が無ければ、使われている名からも選ぶ
    assert _picked_names(["ルカ"], _name_material([], used_names=["ルカ"])) == {"ルカ"}


def test_named_draws_meanings_for_the_name():
    meanings = ["灯", "潮", "鉄", "若木", "夜明け"]
    for seed in range(20):
        ai = _NamingAI(["ルカ"], meanings)
        named(ai, random.Random(seed), _name_material([]), True)

        # 意味を挙げさせてから、選んだ意味を名の候補を出す段に渡す
        assert [output for output, _ in ai.prompts] == [NameMeanings, PersonNameCandidates]
        line = next(row for row in ai.prompts[1][1].splitlines() if row.startswith("名の意味: "))
        drawn = line.removeprefix("名の意味: ").split("、")
        assert 1 <= len(drawn) <= 2 and set(drawn) <= set(meanings)
        assert "名字の意味: 塩田" in ai.prompts[1][1]


def test_named_falls_back_to_the_character_without_meme_meanings():
    for seed in range(10):
        ai = _NamingAI(["ルカ"])
        ai.meanings = []
        named(ai, random.Random(seed), _name_material([]), True)

        line = next(row for row in ai.prompts[1][1].splitlines() if row.startswith("名の意味: "))
        assert set(line.removeprefix("名の意味: ").split("、")) <= {"櫂", "桟橋"}


def test_named_without_meanings():
    ai = _NamingAI(["ルカ"])
    ai.meanings = []
    ai.from_character = []

    draft = named(ai, random.Random(0), _name_material([]), True)

    assert draft is not None and draft.name == "ルカ"
    assert "名の意味: null" in ai.prompts[1][1]


def test_named_keeps_the_authors_name():
    ai = _NamingAI(["ジャコモ", "ルカ"])
    draft = named(ai, random.Random(0), _name_material(["ジャコモ"], hint_name="ジャコモ"), True)

    assert draft is not None and draft.name == "ジャコモ"
    # 渡された名を通すときは意味を選ばない
    assert [output for output, _ in ai.prompts] == [PersonNameCandidates]


def test_list_character_relations(shown, world):
    result = shown(ListCharacterRelations(character_id=world.character_ids[0]))

    assert world.relation_id in [row["id"] for row in result]


def test_list_characters(shown, world):
    result = shown(ListCharacters())

    assert set(world.character_ids) <= {row["id"] for row in result}


def test_read_character(shown, world):
    result = shown(ReadCharacter(character_id=world.character_ids[0], time="1200/04/02", count=3))

    assert result["id"] == world.character_ids[0]
    assert result["name"] == "テスト太郎"
    assert result["text"] == "テスト太郎の説明"
    # その時刻までに起きた行だけを、始まりの古い順に出す(年未定の行は出さない)
    assert [history["description"] for history in result["histories"]] == ["テスト太郎の来歴"]


def test_read_character_hides_later_rows_of_the_same_year(shown, world):
    created = shown(CommitCharacter(CharacterCreateForm(
        name="来歴の時刻テスト", text="説明", kind="人物", location_id=world.location_id, start="1180/05/06",
        histories=[CharacterHistoryRow(start="1200/03/01", description="春に村へ来る"),
                   CharacterHistoryRow(start="1200/10/01", description="秋に村を出る")])))

    result = shown(ReadCharacter(character_id=created["id"], time="1200/06/01"))

    # 同じ年でも、その時刻より後に始まる行は出さない
    assert [(history["start"], history["description"]) for history in result["histories"]] == [
        ("1200/03/01 00:00:00", "春に村へ来る")]


def test_read_character_without_time(shown, world):
    result = shown(ReadCharacter(character_id=world.character_ids[0]))

    # 時刻を渡さなければ、年未定の行も最後に出す
    assert [history["description"] for history in result["histories"]] == ["テスト太郎の来歴", "テスト太郎の年未定の構想"]


def test_read_surroundings(shown, world):
    result = shown(ReadSurroundings(character_id=world.character_ids[0], time="1200/04/02", reach=30))

    assert result["character_id"] == world.character_ids[0]
    assert result["reach"] == 30
    assert world.character_ids[1] in [character["id"] for character in result["characters"]]
    assert world.event_id in [event["id"] for event in result["events"]]


def test_update_character(shown, world):
    result = shown(UpdateCharacter(CharacterUpdateForm(
        id=world.character_ids[1], name="テスト花代", text="改名した", kind="人物",
        main_character=True, start="1171/02/03", end="1261/04/05",
        parameters=[_parameter_row()],
        locations=[CharacterLocationRow(location_id=world.neighbor_id, start="1171/02/03", end="1261/04/05")],
        histories=[CharacterHistoryRow(start=1200, description="改名して村へ移った")])))

    assert result["name"] == "テスト花代"
    assert result["text"] == "改名した"
    assert result["main_character"] is True
    assert (result["start"], result["end"]) == ("1171/02/03 00:00:00", "1261/04/05 00:00:00")
    assert result["parameters"][0]["dialect"] == "西の訛り"
    assert [location["location_id"] for location in result["locations"]] == [world.neighbor_id]
    assert [history["description"] for history in result["histories"]] == ["改名して村へ移った"]


def test_update_character_location(shown, world):
    result = shown(UpdateCharacterLocation(CharacterLocationUpdateForm(
        id=world.character_location_id, character_id=world.character_ids[0], location_id=world.neighbor_id,
        start="1190/01/01", end="1199/12/31")))

    assert result["id"] == world.character_location_id
    assert result["location_id"] == world.neighbor_id
    assert (result["start"], result["end"]) == ("1190/01/01 00:00:00", "1199/12/31 00:00:00")


def test_update_character_relation(shown, world):
    result = shown(UpdateCharacterRelation(CharacterRelationUpdateForm(
        id=world.relation_id, character_1_id=world.character_ids[1], character_2_id=world.character_ids[0],
        relation="許嫁", text="親が決めた", start="1190/01/01", end="1205/01/01",
        histories=[CharacterRelationHistoryRow(start=1195, description="縁談が流れかける")])))

    assert (result["character_1_id"], result["character_2_id"]) == (world.character_ids[1], world.character_ids[0])
    assert (result["relation"], result["text"]) == ("許嫁", "親が決めた")
    assert (result["start"], result["end"]) == ("1190/01/01 00:00:00", "1205/01/01 00:00:00")
    histories = result["histories"]
    assert [{key: value for key, value in row.items() if key != "id"} for row in histories] == [
        {"start": "1195/01/01 00:00:00", "description": "縁談が流れかける"}]

    # 来歴を渡さなければ、今の行はそのまま
    result = shown(UpdateCharacterRelation(CharacterRelationUpdateForm(id=world.relation_id, text="親が決めた縁")))
    assert result["histories"] == histories


def test_find_base_characters(shown):
    story_id = shown(CommitStory(StoryCreateForm(name="素体の作品")))["id"]

    def commit(name: str, sex: str, text: str, **levels: PersonalityLevel) -> int:
        return shown(CommitCharacter(CharacterCreateForm(
            name=name, text=text, story_id=story_id,
            parameters=[CharacterParameterRow(sex=sex, **levels)])))["id"]

    leader = commit("将", "男", "北の国の王", sincerity=PersonalityLevel.HIGH, proactivity=PersonalityLevel.MUST,
                    influence=PersonalityLevel.HIGH)
    schemer = commit("策士", "男", "北の国の宰相", sincerity=PersonalityLevel.LOW, proactivity=PersonalityLevel.HIGH)
    sage = commit("賢女", "女", "南の国の学者", sincerity=PersonalityLevel.HIGH, proactivity=PersonalityLevel.LOW)

    result = shown(FindBaseCharacters(BaseCharacterSearchForm(
        story_id=story_id, traits={"誠実性": "高", "proactivity": "必"})))
    # 策士と賢女はどちらも隔たり 3。一致した軸のある賢女が先
    assert [row["id"] for row in result] == [leader, sage, schemer]
    assert result[0]["distance"] == 0
    assert result[0]["matched"] == ["誠実性", "行動力"]
    assert result[0]["levels"]["影響力"] == "高"
    assert "食欲" not in result[0]["levels"]

    narrowed = shown(FindBaseCharacters(BaseCharacterSearchForm(
        story_id=story_id, traits={"誠実性": "高"}, words=["北の国"], sex="男", limit=1)))
    assert [row["id"] for row in narrowed] == [leader]
