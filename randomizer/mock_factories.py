#!/usr/bin/env python3
from __future__ import annotations

import factory
from factory.random import randgen
from sqlalchemy import select
from sqlalchemy.orm import scoped_session, sessionmaker

from db.schema import (
    CHARACTER_KIND_PERSON,
    Base, Character, CharacterDay, CharacterHistory, CharacterMotivation, CharacterParameter, CharacterLocation,
    CharacterRelation, CharacterSkill, CharacterSkillHistory, Episode, Event, EventAction, EventCharacter, Idea,
    IdeaHistory, Location, Plot, Story,
)
from db.stamp import Stamp
from randomizer.random_character_generator import _personality

_session = scoped_session(sessionmaker())

_LOCALE = "ja_JP"
_YEAR_RANGE = (4000, 5000)

# 実際の生成では人物説明に合わせて AI が決める。ここはダミーの行を積むだけなので、少ない候補からのサイコロでよい
_SEX_CHOICES = ("男", "女", "不定")
_BUILD_CHOICES = ("細身", "小柄", "がっしり", "長身", "ふくよか", "痩身")
_HISTORY_KIND_CHOICES = ("持ち物", "記憶", "隠し事")
_TONE_CHOICES = ("丁寧", "ぶっきらぼう", "早口", "のんびり", "無口", "高圧的")
_FIRST_PERSON_CHOICES = ("わたし", "俺", "僕", "あたし", "自分", "うち")
_SECOND_PERSON_CHOICES = ("あなた", "君", "お前", "そちら", "あんた")
_THIRD_PERSON_CHOICES = ("さん", "くん", "ちゃん", "殿", "氏")

_LOCATION_KINDS = ("世界線", "惑星", "大陸", "国", "地方", "都市", "町", "村", "森", "山", "海", "島")
_ENVIRONMENTS = ("温帯", "寒帯", "乾燥帯", "熱帯", "高地", "沿岸", "湿地", "砂漠", "凍土")
_SAMPLE_REGIONS = ("北欧", "地中海沿岸", "東アジア", "中東", "南米", "東欧", "東南アジア", "北米平原")
_SAMPLE_CULTURES = ("遊牧", "稲作", "狩猟採集", "交易", "漁労", "牧畜", "都市商業")
_SAMPLE_ERAS = ("古代", "中世", "近世", "産業革命期", "近代", "現代", "近未来")
_CHARACTER_KINDS = (CHARACTER_KIND_PERSON,) * 7 + ("国", "組織", "商会", "氏族", "集団", "物")
_SKILL_NAMES = ("剣術", "弓術", "火の魔法", "治癒の術", "鍛冶", "交渉", "読み書き", "薬草の見分け", "操船", "隠密")
_IDEA_KINDS = ("地名", "人名", "組織", "技術", "魔法", "制度", "道具", "生物", "慣習")
_RELATIONS = ("幼なじみ", "友人", "兄弟", "師弟", "商売仲間", "隣人", "恋人", "親子")
_MOTIVATIONS = ("一人前と認められたい", "店を大きくしたい", "あの人ともっと話したい", "町を出て旅をしたい", "家族を楽にさせたい",
                "昔の約束を果たしたい", "静かに暮らしたい")
_ACTION_KINDS = ("眠る", "食べる", "働く", "用事", "話す", "休む", "移動")


def bind(engine) -> None:
    _session.configure(bind=engine)


def commit() -> None:
    _session.commit()


def close() -> None:
    _session.remove()


def _random_stamp(after: Stamp | None = None) -> Stamp:
    low = after.western_digits[0] if after is not None else _YEAR_RANGE[0]
    year = randgen.randint(low, max(low, _YEAR_RANGE[1]))
    return Stamp.western(year, randgen.randint(1, 12), randgen.randint(1, 28),
                         randgen.randint(0, 23), randgen.randint(0, 59), randgen.randint(0, 59))


def _pick_id(model: type[Base], factory_class: type[factory.Factory] | None = None, p_none: float = 0.0) -> int | None:
    if p_none and randgen.random() < p_none:
        return None
    ids = _session.scalars(select(model.id)).all()
    if ids:
        return randgen.choice(ids)
    if factory_class is None:
        return None
    return factory_class().id


def _pool(model: type[Base], factory_name: str | None = None, p_none: float = 0.0) -> factory.LazyFunction:
    # 参照先のファクトリはこの後で定義されるので、名前で持って呼ぶときに引く
    return factory.LazyFunction(
        lambda: _pick_id(model, globals()[factory_name] if factory_name else None, p_none))


def _optional_stamp(p_none: float = 0.3) -> factory.LazyFunction:
    return factory.LazyFunction(
        lambda: None if randgen.random() < p_none else _random_stamp())


def _end_after_start(p_none: float = 0.5) -> factory.LazyAttribute:
    return factory.LazyAttribute(
        lambda o: None if o.start is None or randgen.random() < p_none
        else _random_stamp(after=o.start))


def _text() -> factory.Faker:
    return factory.Faker("text", max_nb_chars=200, locale=_LOCALE)


class _ModelFactory(factory.alchemy.SQLAlchemyModelFactory):
    class Meta:
        abstract = True
        sqlalchemy_session = _session
        sqlalchemy_session_persistence = "flush"


class LocationFactory(_ModelFactory):
    class Meta:
        model = Location

    name = factory.Sequence(lambda n: f"土地{n}")
    kind = factory.Faker("random_element", elements=_LOCATION_KINDS)
    text = _text()
    parent_id = _pool(Location, p_none=0.15)

    location_world = factory.Faker("random_int", min=0, max=9)
    location_planet = factory.Faker("random_int", min=0, max=5)
    location_longitude = factory.Faker("pyfloat", min_value=-180, max_value=180, right_digits=3)
    location_latitude = factory.Faker("pyfloat", min_value=-90, max_value=90, right_digits=3)
    location_altitude = factory.Faker("pyfloat", min_value=0, max_value=3000, right_digits=1)

    area = factory.Faker("pyfloat", min_value=1, max_value=1_000_000, right_digits=1)
    environment = factory.Faker("random_element", elements=_ENVIRONMENTS)
    sample_region = factory.Faker("random_element", elements=_SAMPLE_REGIONS)
    sample_culture = factory.Faker("random_element", elements=_SAMPLE_CULTURES)
    sample_era = factory.Faker("random_element", elements=_SAMPLE_ERAS)

    start = _optional_stamp()
    end = _end_after_start()
    active_random_generation = factory.Faker("pybool")


class CharacterFactory(_ModelFactory):
    class Meta:
        model = Character

    name = factory.Faker("name", locale=_LOCALE)
    kind = factory.Faker("random_element", elements=_CHARACTER_KINDS)
    main_character = factory.Faker("pybool")
    text = _text()

    start = _optional_stamp()
    end = _end_after_start()


class CharacterParameterFactory(_ModelFactory):
    class Meta:
        model = CharacterParameter
        # `build` は CharacterParameter の列名と `Factory.build()` が衝突する
        rename = {"build_": "build"}

    character_id = _pool(Character, "CharacterFactory")
    start = _optional_stamp()

    family_name = factory.Faker("last_name", locale=_LOCALE)
    sex = factory.Faker("random_element", elements=_SEX_CHOICES)
    height = factory.Faker("pyfloat", min_value=140, max_value=195, right_digits=1)
    build_ = factory.Faker("random_element", elements=_BUILD_CHOICES)

    first_person = factory.Faker("random_element", elements=_FIRST_PERSON_CHOICES)
    second_person = factory.Faker("random_element", elements=_SECOND_PERSON_CHOICES)
    third_person = factory.Faker("random_element", elements=_THIRD_PERSON_CHOICES)
    tone = factory.Faker("random_element", elements=_TONE_CHOICES)

    sincerity = _personality()
    curiosity = _personality()
    proactivity = _personality()
    cooperativeness = _personality()
    sociability = _personality()
    emotional_expression = _personality()
    self_esteem = _personality()
    self_efficacy = _personality()
    stress_resilience = _personality()
    flexibility_of_values = _personality()
    sensitivity = _personality()
    imagination = _personality()
    self_control = _personality()
    attachment_anxiety = _personality()
    intimacy_avoidance = _personality()
    influence = _personality()


class CharacterHistoryFactory(_ModelFactory):
    class Meta:
        model = CharacterHistory

    character_id = _pool(Character, "CharacterFactory")
    start = _optional_stamp()
    kind = factory.LazyFunction(lambda: None if randgen.random() < 0.6 else randgen.choice(_HISTORY_KIND_CHOICES))
    description = _text()


class CharacterSkillFactory(_ModelFactory):
    class Meta:
        model = CharacterSkill

    character_id = _pool(Character, "CharacterFactory")
    name = factory.Faker("random_element", elements=_SKILL_NAMES)
    kind = factory.LazyFunction(lambda: None if randgen.random() < 0.7 else "装い")
    text = _text()


class CharacterSkillHistoryFactory(_ModelFactory):
    class Meta:
        model = CharacterSkillHistory

    character_skill_id = _pool(CharacterSkill, "CharacterSkillFactory")
    start = _optional_stamp()
    description = _text()


class EventFactory(_ModelFactory):
    class Meta:
        model = Event

    name = factory.Sequence(lambda n: f"出来事{n}")
    hidden = factory.Faker("boolean", chance_of_getting_true=10)
    text = _text()
    time = factory.LazyFunction(_random_stamp)
    parent_event_id = _pool(Event, p_none=0.3)
    location_id = _pool(Location, "LocationFactory", p_none=0.1)
    end = factory.LazyAttribute(lambda o: None if randgen.random() < 0.5 else _random_stamp(after=o.time))


class EventCharacterFactory(_ModelFactory):
    class Meta:
        model = EventCharacter

    event_id = _pool(Event, "EventFactory")
    character_id = _pool(Character, "CharacterFactory")


class CharacterLocationFactory(_ModelFactory):
    class Meta:
        model = CharacterLocation

    character_id = _pool(Character, "CharacterFactory")
    location_id = _pool(Location, "LocationFactory")
    start = _optional_stamp()
    end = _end_after_start()


class IdeaFactory(_ModelFactory):
    class Meta:
        model = Idea

    name = factory.Sequence(lambda n: f"アイデア{n}")
    kind = factory.Faker("random_element", elements=_IDEA_KINDS)
    text = _text()
    parent_idea_id = _pool(Idea, p_none=0.3)
    # 効く時期は履歴の行で持つ(始まりの空いた行は時期未定として、時刻のある引き方から外れる)
    histories = factory.LazyAttribute(lambda o: [
        IdeaHistory(name=o.name, start=None if randgen.random() < 0.3 else _random_stamp())])


class StoryFactory(_ModelFactory):
    class Meta:
        model = Story

    name = factory.Sequence(lambda n: f"作品{n}")
    text = _text()


class PlotFactory(_ModelFactory):
    class Meta:
        model = Plot

    story_id = _pool(Story, "StoryFactory")
    name = factory.Faker("sentence", nb_words=4, locale=_LOCALE)
    text = _text()
    start = _optional_stamp()
    end = _end_after_start()
    location_id = _pool(Location, "LocationFactory", p_none=0.1)


class EpisodeFactory(_ModelFactory):
    class Meta:
        model = Episode

    class Params:
        # 作品・題・時刻は話のプロットが持つ
        story_id = _pool(Story, "StoryFactory")
        title = factory.Faker("sentence", nb_words=4, locale=_LOCALE)
        start = _optional_stamp()
        end = _end_after_start()

    main_text = _text()
    viewpoint_character_id = _pool(Character, "CharacterFactory", p_none=0.3)
    # 話はプロットから作るので、話ごとにプロットを一つ足して結ぶ
    plot_id = factory.LazyAttribute(lambda o: PlotFactory(story_id=o.story_id, name=o.title, start=o.start, end=o.end).id)


class CharacterRelationFactory(_ModelFactory):
    class Meta:
        model = CharacterRelation

    character_1_id = _pool(Character, "CharacterFactory")
    character_2_id = _pool(Character, "CharacterFactory")
    relation = factory.Faker("random_element", elements=_RELATIONS)
    text = _text()
    start = _optional_stamp()


class CharacterMotivationFactory(_ModelFactory):
    class Meta:
        model = CharacterMotivation

    character_id = _pool(Character, "CharacterFactory")
    start = factory.LazyFunction(_random_stamp)
    end = _end_after_start()
    strength = factory.Faker("random_int", min=1, max=5)
    text = factory.Faker("random_element", elements=_MOTIVATIONS)


class CharacterDayFactory(_ModelFactory):
    """人物の一日の記録。日付は 0 時(`date`)で、満ち足り方は 0〜100。"""

    class Meta:
        model = CharacterDay

    character_id = _pool(Character, "CharacterFactory")
    date = factory.LazyFunction(lambda: Stamp.western(*_random_stamp().western_digits[:3]))
    food = factory.Faker("random_int", min=40, max=100)
    sleep = factory.Faker("random_int", min=40, max=100)
    touch = factory.Faker("random_int", min=40, max=100)
    load = factory.Faker("random_int", min=0, max=30)
    bedtime = factory.Faker("random_int", min=20, max=26)


class EventActionFactory(_ModelFactory):
    class Meta:
        model = EventAction

    character_id = _pool(Character, "CharacterFactory")
    time = factory.LazyFunction(_random_stamp)
    location_id = _pool(Location, "LocationFactory")
    kind = factory.Faker("random_element", elements=_ACTION_KINDS)
    text = factory.Faker("sentence", nb_words=6, locale=_LOCALE)
    sleepiness = factory.Faker("random_int", min=0, max=100)
    hunger = factory.Faker("random_int", min=0, max=100)
    desire = factory.Faker("random_int", min=0, max=100)
    load = factory.Faker("random_int", min=0, max=5)


# 外部キーの参照先が先に埋まる順
ALL_FACTORIES = (
    LocationFactory,
    CharacterFactory,
    CharacterParameterFactory,
    CharacterHistoryFactory,
    CharacterSkillFactory,
    CharacterSkillHistoryFactory,
    EventFactory,
    EventCharacterFactory,
    CharacterLocationFactory,
    IdeaFactory,
    StoryFactory,
    PlotFactory,
    EpisodeFactory,
    CharacterRelationFactory,
    CharacterMotivationFactory,
    CharacterDayFactory,
    EventActionFactory,
)
