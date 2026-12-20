"""テストは手元の PostGIS のテスト用の db(`novel_test`)だけを読み書きする。`tool.test` を最初に import して db を固定する。"""
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest

from tool.test import ensure_test_db  # schema より先に読む(db をテスト用の db に固定)
from tool.test.mock_ai_client import MockAIClient
from tool.test.mock_embedder import MockEmbedder
from db.schema import (
    Character, CharacterHistory, CharacterParameter, CharacterLocation, CharacterRelation, CharacterRelationKnower, Episode,
    Event, EventCharacter, EventSeed, Idea, IdeaHistory, Location, Meme, MemeCategory, Oracle, Plot, PlotCharacter,
    Story, engine, get_env_session,
)
from data_access_logic.entrypoint import Entrypoint


@pytest.fixture(scope="session", autouse=True)
def prepared_test_db() -> None:
    ensure_test_db()
    engine.dispose()  # 作り直す前の db を掴んでいる接続を捨てる


@pytest.fixture(autouse=True)
def mock_ai(monkeypatch: pytest.MonkeyPatch) -> MockAIClient:
    """入口は `ai` を省くと `ai.claude_code.ai_client` を使うので、その `generate` をモックへ差し替える。"""
    from ai.claude_code import ai_client
    mock = MockAIClient(seed=0)
    monkeypatch.setattr(ai_client, "generate", mock.generate)
    monkeypatch.setattr(ai_client, "session", mock.session)
    return mock


@pytest.fixture(autouse=True)
def local_session(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    """手番のファイルと人物役の書き出しを、テストごとの空の場所に置く。手元の `.cache` には本物の話の手番があり、
    テストの話 id がそれと重なると消してしまう。手元の流れで回す(web のセッションで回しても API へ向けない)。"""
    from data_access_logic.episode_session import store
    from tool import episode_session
    monkeypatch.setattr(store, "ROOT", tmp_path / "episode_session")
    monkeypatch.setattr(episode_session, "OUT_DIR", tmp_path / "out")
    monkeypatch.delenv("CLAUDE_CODE_REMOTE", raising=False)


@pytest.fixture(autouse=True)
def mock_embedder(monkeypatch: pytest.MonkeyPatch) -> MockEmbedder:
    """手元の既定は Bedrock を呼ぶので、偽物に差し替える(本物を呼ぶテストは `tests/bedrock/` で、印を付けて分ける)。"""
    from data_access_logic import embedder
    mock = MockEmbedder()
    monkeypatch.setattr(embedder, "_default", lambda: mock)
    return mock


@pytest.fixture
def shown(capsys: pytest.CaptureFixture[str]) -> Callable[[Entrypoint], Any]:
    """claude が CLI から呼ぶのと同じく `show()` を呼び、標準出力の JSON を読んで返す。"""
    def show(entrypoint: Entrypoint) -> Any:
        capsys.readouterr()
        entrypoint.show()
        return json.loads(capsys.readouterr().out)
    return show


@dataclass
class World:
    planet_id: int
    location_id: int
    neighbor_id: int
    story_id: int
    character_ids: list[int]
    character_location_id: int
    relation_id: int
    event_id: int
    child_event_id: int
    episode_id: int
    idea_id: int
    child_idea_id: int
    meme_id: int
    oracle_id: int
    event_seed_id: int


def _parameter(start: str | None, sex: str) -> CharacterParameter:
    return CharacterParameter(
        start=start, family_name="テスト家", sex=sex, height=170.5, build="細身",
        first_person="私", second_person="あなた", third_person="あの人", tone="丁寧", dialect="標準語",
        sincerity="高", curiosity="並", proactivity="低", cooperativeness="高", sociability="並",
        emotional_expression="低", self_esteem="並", self_efficacy="高", stress_resilience="並",
        flexibility_of_values="低", sensitivity="高", imagination="必")


@pytest.fixture
def world() -> Iterator[World]:
    """テストごとに、互いに結び付いた一揃いの行(星・場所・作品・人物・出来事・話・アイデアなど)を足す。
    写した本番の行と混ざっても、返した id で自分の行を指せる。"""
    with get_env_session() as s:
        planet = Location(name="テスト星", kind="星", text="テスト用の星", area=500000000, start="1000", end="3000")
        s.add(planet)
        s.flush()
        location = Location(
            name="テスト都", kind="都市", text="テスト用の都", parent_id=planet.id, location_world=1,
            location_planet=planet.id, location_longitude=135.5, location_latitude=35.0, location_altitude=50,
            area=1000, environment="温帯", sample_region="地中海沿岸", sample_culture="都市国家",
            sample_era="中世", start="1100", end="2900")
        s.add(location)
        s.flush()
        neighbor = Location(
            name="テスト村", kind="村", text="テスト用の村", parent_id=planet.id, location_world=1,
            location_planet=planet.id, location_longitude=136.0, location_latitude=35.5, location_altitude=300,
            polygon={"type": "Polygon", "coordinates": [[[135.9, 35.4], [136.1, 35.4], [136.1, 35.6], [135.9, 35.4]]]},
            area=100, environment="山地", start="1150")
        s.add(neighbor)
        s.flush()
        story = Story(name="テスト作品", text="テスト用の作品")
        s.add(story)
        characters = [
            Character(name=name, text=f"{name}の説明", kind="人物",
                      main_character=main,
                      end="1260/01/01", parameters=[_parameter("1170/01/01", sex)],
                      histories=[CharacterHistory(start=1190, description=f"{name}の来歴"),
                                 CharacterHistory(description=f"{name}の年未定の構想")])
            for name, sex, main in (("テスト太郎", "男", True), ("テスト花子", "女", False))]
        s.add_all(characters)
        s.flush()
        character_locations = [CharacterLocation(character_id=character.id, location_id=location.id, start="1170/01/01")
                               for character in characters]
        s.add_all(character_locations)
        # 花子も太郎からの見方を知っている(関係の行は、知る相手に入っていなければ character_2 も知らない)
        relation = CharacterRelation(character_1_id=characters[0].id, character_2_id=characters[1].id,
                                     relation="幼なじみ", text="同じ通りで育った", start="1175/01/01",
                                     knowers=[CharacterRelationKnower(knower_id=characters[1].id, start="1175/01/01")])
        s.add(relation)
        event = Event(name="テスト市", text="市が立った", hidden=False,
                      time="1200/04/01 12:00:00", location_id=location.id, end="1200/04/02",
                      event_characters=[EventCharacter(character_id=character.id) for character in characters])
        s.add(event)
        s.flush()
        child_event = Event(name="テスト取引", text="取引がまとまった",
                            time="1200/04/01 15:00:00", location_id=location.id, parent_event_id=event.id)
        s.add(child_event)
        plot = Plot(story_id=story.id, name="テスト第一話", text="市で出会う", location_id=location.id,
                    start="1200/04/01 12:00:00", end="1200/04/01 18:00:00",
                    plot_characters=[PlotCharacter(character_id=character.id) for character in characters])
        s.add(plot)
        s.flush()
        episode = Episode(main_text="市で二人が出会った。", plot_id=plot.id)
        s.add(episode)
        s.flush()
        idea = Idea(name="テスト魔導", kind="技術", text="テスト用の技術",
                    histories=[IdeaHistory(location_id=location.id, start="1150/01/01", name="テスト術",
                                           detail="都での呼び名")])
        s.add(idea)
        s.flush()
        child_idea = Idea(name="テスト魔導炉", kind="技術", text="テスト魔導の炉", parent_idea_id=idea.id,
                          histories=[IdeaHistory(location_id=location.id, name="テスト魔導炉")])
        meme = Meme(text="テストの信条", category=MemeCategory.BELIEF)
        oracle = Oracle(title="テストの覚え書き", text="テスト用の覚え書き")
        event_seed = EventSeed(text="テストの種", consolidated=False)
        s.add_all([child_idea, meme, oracle, event_seed])
        s.commit()
        yield World(
            planet_id=planet.id, location_id=location.id, neighbor_id=neighbor.id, story_id=story.id,
            character_ids=[character.id for character in characters], character_location_id=character_locations[0].id,
            relation_id=relation.id, event_id=event.id, child_event_id=child_event.id, episode_id=episode.id,
            idea_id=idea.id, child_idea_id=child_idea.id, meme_id=meme.id, oracle_id=oracle.id,
            event_seed_id=event_seed.id)
