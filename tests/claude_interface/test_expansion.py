"""世界の展開と、展開の中で足した出来事の結び、一行ずつ足す入口・表をまたぐ検索。"""
import pytest
from sqlalchemy import select

from data_access_logic.character.add_knower import AddKnower
from data_access_logic.character.append_history import AppendCharacterHistory
from data_access_logic.character.append_relation_history import AppendRelationHistory
from data_access_logic.character.commit_character import CommitCharacter
from data_access_logic.character.delete_character import DeleteCharacter
from data_access_logic.character.form import CharacterCreateForm
from data_access_logic.character.record import CharacterHistoryRow, CharacterRelationHistoryRow
from data_access_logic.expansion.finish_expansion import FinishExpansion
from data_access_logic.expansion.form import ExpansionCreateForm, ExpansionFinishForm
from data_access_logic.expansion.list_expansions import ListExpansions
from data_access_logic.expansion.read_expansion import ReadExpansion
from data_access_logic.expansion.start_expansion import StartExpansion
from data_access_logic.idea.append_history import AppendIdeaHistory
from data_access_logic.idea.record import IdeaHistoryRow
from data_access_logic.knowers import KnowerRow
from data_access_logic.location.append_history import AppendLocationHistory
from data_access_logic.location.record import LocationHistoryRow
from data_access_logic.world.search_world import SearchWorld
from db.guard import ProtectedRowError
from db.schema import (
    Character, CharacterDay, CharacterHistory, CharacterHistoryKnower, Event, EventAction, Expansion, LocationHistory, Meme,
    get_env_session,
)
from db.stamp import Stamp
from db.writer import writing


def _start(shown, **fields) -> int:
    return shown(StartExpansion(ExpansionCreateForm(mode="author", prompt="テストの一言", **fields)))["id"]


def test_start_and_finish_expansion(shown, world):
    expansion_id = _start(shown, story_id=world.story_id, time="1200/01/01")
    finished = shown(FinishExpansion(ExpansionFinishForm(id=expansion_id, summary="足した")))
    assert finished["status"] == "done" and finished["summary"] == "足した" and finished["time"] == "1200/01/01 00:00:00"
    with pytest.raises(ValueError):
        FinishExpansion(ExpansionFinishForm(id=expansion_id)).run()


def test_events_added_in_an_expansion_are_linked_to_it(shown, world):
    expansion_id = _start(shown)
    with writing("ai", expansion_id), get_env_session() as s, s.begin():
        inside = Event(name="展開で足した出来事", text="", time=Stamp(1200, 2, 1))
        s.add(inside)
        s.flush()
        inside_id = inside.id
    with get_env_session() as s, s.begin():
        outside = Event(name="展開の外の出来事", text="", time=Stamp(1200, 2, 2))
        s.add(outside)
        s.flush()
        outside_id = outside.id
    with get_env_session() as s:
        assert s.get_one(Event, inside_id).expansion_id == expansion_id
        assert s.get_one(Event, outside_id).expansion_id is None

    detail = shown(ReadExpansion(expansion_id=expansion_id))

    assert [event["id"] for event in detail["events"]] == [inside_id]
    assert any(item["id"] == expansion_id for item in shown(ListExpansions(limit=5)))


def test_delete_character_who_acted_in_character_mode(shown, world):
    """人物モードで動いた人物も消せる。行動と一日の記録は消え、展開は主役を空にして記録として残る。"""
    actor = shown(CommitCharacter(CharacterCreateForm(name="消える使い走り")))["id"]
    expansion_id = shown(StartExpansion(ExpansionCreateForm(mode="character", actor_id=actor, time="1200/01/01")))["id"]
    with writing("ai", expansion_id), get_env_session() as s, s.begin():
        s.add(EventAction(character_id=actor, expansion_id=expansion_id, time="1200/01/01 08:00:00",
                          location_id=world.location_id, kind="働く", text="荷を運ぶ", sleepiness=10, hunger=20, desire=0,
                          load=1))
        s.add(CharacterDay(character_id=actor, expansion_id=expansion_id, date="1200/01/01", food=90, sleep=90, touch=90,
                           load=1, bedtime=22))

    shown(DeleteCharacter(actor))

    with get_env_session() as s:
        assert s.get(Character, actor) is None
        assert s.scalars(select(EventAction.id).where(EventAction.character_id == actor)).all() == []
        assert s.scalars(select(CharacterDay.id).where(CharacterDay.character_id == actor)).all() == []
        assert s.get_one(Expansion, expansion_id).actor_id is None


def test_append_entrances_add_one_row_without_touching_others(shown, world):
    character_id = world.character_ids[0]
    with get_env_session() as s:
        before = len(s.get_one(Character, character_id).histories)

    with writing("ai_append"):
        added = shown(AppendCharacterHistory(character_id=character_id, history=CharacterHistoryRow(
            start="1200/03/01", kind="記憶", description="港の火事を覚えている")))
        place = shown(AppendLocationHistory(location_id=world.location_id, history=LocationHistoryRow(
            start="1200/03/01", description="港で火事が起きる")))
        called = shown(AppendIdeaHistory(idea_id=world.idea_id, history=IdeaHistoryRow(
            start="1200", name="港の呼び名", knowers=[KnowerRow(knower_id=character_id)])))
        knower = shown(AddKnower(table="character_history", row_id=added["id"],
                                 knower=KnowerRow(knower_id=world.character_ids[1], start="1200/04/01")))
        relation = shown(AppendRelationHistory(character_relation_id=world.relation_id,
                                               history=CharacterRelationHistoryRow(start="1200", description="港で会う")))

    assert relation["table"] == "character_relation_history" and called["table"] == "idea_history"
    with get_env_session() as s:
        histories = s.get_one(Character, character_id).histories
        assert len(histories) == before + 1
        row = s.get_one(CharacterHistory, added["id"])
        assert row.origin == "ai"
        assert {knower.knower_id for knower in row.knowers} == set(world.character_ids)
        assert s.get_one(CharacterHistoryKnower, knower["id"]).start == Stamp.parse("1200/04/01")
        assert s.get_one(LocationHistory, place["id"]).knowers == []
    with pytest.raises(ValueError, match="もう入っている"):
        AddKnower(table="character_history", row_id=added["id"], knower=KnowerRow(knower_id=character_id)).run()


def test_append_writer_cannot_use_replacing_entrances(world):
    from data_access_logic.character.form import CharacterUpdateForm
    from data_access_logic.character.update_character import UpdateCharacter

    with pytest.raises(ProtectedRowError), writing("ai_append"):
        UpdateCharacter(CharacterUpdateForm(id=world.character_ids[0], histories=[])).run()


def test_search_world_finds_rows_across_tables(shown, world):
    with get_env_session() as s:
        character = s.get_one(Character, world.character_ids[0])
        event = s.get_one(Event, world.event_id)
        word = character.name
        event_name = event.name

    # テストを回すたびに同じ名前の行が増えるので、件数で切らない
    result = shown(SearchWorld(words=[word, event_name], story_id=world.story_id, limit_per_table=10**6))

    tables = {(hit["table"], hit["id"]) for hit in result["hits"]}
    assert ("character", world.character_ids[0]) in tables
    assert ("event", world.event_id) in tables
    hit = next(hit for hit in result["hits"] if hit["table"] == "character" and hit["id"] == world.character_ids[0])
    assert word in hit["words"] and hit["origin"] == "user"
    assert any(linked["table"] == "character" for linked in hit["linked"])


def test_ai_writer_can_commit_events_without_touching_user_memes(shown, world, mock_ai):
    """出来事の確定に続くミームの対づけ・種のまとめは、AI の書き手のあいだは作者のミーム・種を直さない。"""
    from data_access_logic.event.commit_event import CommitEvent
    from data_access_logic.event.form import EventCreateForm

    expansion_id = _start(shown)
    with get_env_session() as s:
        assert s.get_one(Meme, world.meme_id).anti_meme_id is None
    with writing("ai", expansion_id):
        record = CommitEvent(EventCreateForm(name="展開の出来事", time="1200/05/01", text="港で疫病が流行った",
                                             location_id=world.location_id)).run()
    assert isinstance(record, dict)
    with get_env_session() as s:
        assert s.get_one(Event, record["id"]).origin == "ai"
        assert s.get_one(Meme, world.meme_id).anti_meme_id is None
