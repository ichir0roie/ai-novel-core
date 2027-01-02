#!/usr/bin/env python3
"""人物・人物以外の対象(国・組織・集団・物)を一件生む。中身(説明・年齢・口調)→ 関係する設定と世界との食い違いの検め
(`consistency.py`)→ 人物なら体の跡と装い(`looks.py`)→ 名付け(`naming.py`)、の順に AI に決めさせる。

名前は中身が決まったあとに、その内容と居場所から候補を出させ、同じ場所・世界にいる人物・対象の名を避けてサイコロで選ぶ。

db だけの段(`birth_sources` → 語をアイデアと照らす `resolve_ideas` → `save_character`)と、AI・乱数だけの段
(`character_content` → `character_creation`)に分けてある。流れ(`data_access_logic/flows/character.py`)がつなぐ。
"""
from __future__ import annotations

import logging
import random
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ai.instructions.materials import TIME_NOTE
from ai.instructions.naming import NAME_PLACEHOLDER, fill_name_placeholder
from data_access_logic import constants
from data_access_logic.ai_client import AIClient
from data_access_logic.character.cast import years_between
from data_access_logic.character.consistency import Reconciled, reconciled
from data_access_logic.character.form import CharacterForm, CharacterParameterForm
from data_access_logic.character.generator_models import (
    BirthLocationMaterial, BirthSources, CharacterBirthMaterialSerialized, CharacterContent, CharacterCreation,
    CharacterNameMaterialSerialized, CharacterWriting, CompletionTarget, HistoryItemDraft, NearbyCharacter, NonPersonContentDraft,
    PersonContentDraft, PersonNameDraft, StoryElementsDraft, StoryElementsRequestSerialized, WornCreation,
)
from data_access_logic.character.histories import add_history, histories_at
from data_access_logic.character.looks import Looks, LooksMaterial, looks
from data_access_logic.character.models import CharacterParameterValues
from data_access_logic.character.naming import named
from data_access_logic.character.parameters import overlay, parameter_row, parameters_at
from data_access_logic.character.record import CharacterHistoryRow, CharacterSkillHistoryRow
from data_access_logic.character.skills import OUTFIT_KIND
from data_access_logic.idea.models import IdeaContextMaterial, IdeaMaterial
from data_access_logic.meme.extractor import draw_from, meme_pool, position_legend
from data_access_logic.meme.models import DrawnMeme
from data_access_logic.query import common_query, dictionary_query, story_creation_query
from data_access_logic.story.models import StoryPlotMaterial
from db.child_lists import replaced_histories
from db.row_values import check_period
from db.ruby import has_kanji
from db.schema import (
    CHARACTER_KIND_PERSON, PERSONALITY_LEVELS, Character, CharacterHistory, CharacterLocation, CharacterSkill,
    CharacterSkillHistory, Location, StyleScope,
)
from db.stamp import Stamp

logger = logging.getLogger(__name__)

_ELEMENTS_SYSTEM = """\
渡す筋書きから、人物が就きうる、互いに重ならない立場・職業・関わり方を、漏らさず一つずつ抜き出す。
筋書きに出てくる特定の人物が担う役どころそのものは抜き出さない。
渡す現在の時刻にまだ始まっていない立場(筋書きで後の年に起きる出来事や、「この時刻より後に始まる設定(まだ無い)」を前提にする立場)は抜き出さない。"""

# 人物・対象のどちらを作るときにも足す、材料の読み方と出力の決まり
_CREATION_NOTE = f"""\
「決まっている」の値が null でなければ、その値をそのまま使う。
「指定」と「登場する話のプロット」の役どころは核にする。
「体現する要素」を渡したときは、それをこの一件の核にする。
「既にいる人物・対象」と、立場・能力・関係を重ねない。ただし指定・プロットが求める立場はそのまま使う。
「この時刻より後に始まる設定(まだ無い)」に当たる立場・仕事・組織・技術・出来事は、まだ世に無いものとして、どこにも出さない。
説明・来歴・行動原理には、現在の時刻までのことだけを書く。
この一件の現在の住まい・仕事場・拠点は、「出身」の場所かその中に置く。
「登場する話のプロット」を渡したときは、この一件がその話で、指定の役どころを果たせる年齢・立場にし、来歴にプロットと食い違う出来事・プロットでこれから起きる出来事を書かない。
「行動原理(ミーム)」を渡したときは、振られた古今表裏(渡す凡例のとおり)を変えずに、ミームどうしの関係を principle に書く。ミームの文面を書き写さない。
説明の中でこの一件を指すときは、名前を書かず必ず「{NAME_PLACEHOLDER}」と書く。

{TIME_NOTE}"""

_PERSON_SYSTEM = f"""\
新しく生まれる人物1件の、人物説明・年齢・性格・背丈・体格・口調などを決める。
参考地域・参考文化・参考時代は、固有名詞を持ち込まず、地理・気候・生業・価値観の手がかりにする。
年齢・性格(各軸は渡す五段階)・背丈・体格は、行動原理(ミーム)の古今表裏と、出自・生い立ち・人物像から決める。段階の語を人物説明に書き写さない。
性別・一人称・二人称・三人称・口調・方言は、「決まっている」が null なら決め、null でなければそのまま返す。

{_CREATION_NOTE}"""

_THING_SYSTEM = f"""\
ある場所と、そこに居る人物・既にある対象を渡すので、この場所を拠り所に生まれる人物以外の対象(国・組織・集団・物など)を1件決める。

{_CREATION_NOTE}"""


def story_elements(ai: AIClient, sources: BirthSources, time: Stamp) -> list[str]:
    """筋書きから人物が生きうる立場を抜き出す。抜き出しと選択(`rng.choice`)を分けることで、複数の立場を持つ筋書きでも
    生成のたびランダムに割り振られるようにし、モデルが生成時に自由選択して同じ立場へ偏るのを防ぐ。
    同じ場所・時刻に何人か生むときは、一度だけ抜き出して使い回す(`GenerateCharacters`)。"""
    if not sources.stories:
        return []
    request = StoryElementsRequestSerialized(time=time, stories=sources.stories, later_ideas=sources.later_ideas)
    decided = ai.generate(request.model_dump_json(indent=2), StoryElementsDraft,
                          system=_ELEMENTS_SYSTEM, style_scope=StyleScope.CHARACTER)
    return [] if decided is None else decided.elements


def _nearby_characters(s: Session, born_location_id: int | None, time: Stamp) -> list[Character]:
    """件数は `constants.NEARBY_CHARACTER_LIMIT` まで(祖先をたどるほど無際限に増えるため)。"""
    if born_location_id is None:
        return []
    location_ids = [step.id for step in common_query.location_path(s, born_location_id)]
    ids = s.scalars(common_query.resident_character_ids_select(location_ids, time)
                    .limit(constants.NEARBY_CHARACTER_LIMIT)).all()
    return list(s.scalars(select(Character).where(Character.id.in_(ids))).all()) if ids else []


def _resident_names(s: Session, born_location_id: int | None, time: Stamp) -> list[str]:
    """居場所とその上位・配下にいる人物・対象の名。同じ回に作ったばかりの人物も入る。"""
    if born_location_id is None:
        return []
    location_ids = {step.id for step in common_query.location_path(s, born_location_id)}
    location_ids.update(common_query.descendant_location_ids(s, born_location_id))
    return list(s.scalars(common_query.resident_names_select(location_ids, time)).all())


def _meme_categories(person: bool) -> tuple[str, ...]:
    return constants.MEME_PERSON_CATEGORIES if person else constants.MEME_NON_PERSON_CATEGORIES


def birth_sources(s: Session, born_location_id: int | None, time: Stamp, person: bool) -> BirthSources:
    born_location, stories, later_ideas = None, [], []
    if born_location_id is not None:
        born_location = s.scalar(
            select(Location).where(Location.id == born_location_id)
            .options(joinedload(Location.parent)).execution_options(populate_existing=True))
        stories = story_creation_query.load_location_story(s, born_location_id)
        later_ideas = s.scalars(dictionary_query.later_ideas_select(
            common_query.idea_scope_ids(s, born_location_id), time)).all()
    return BirthSources(
        born_location=BirthLocationMaterial.model_validate(born_location) if born_location is not None else None,
        stories=[StoryPlotMaterial.model_validate(story) for story in stories],
        later_ideas=[IdeaMaterial.model_validate(idea) for idea in later_ideas],
        nearby_characters=[NearbyCharacter(name=character.name, kind=character.kind, text=character.text,
                                           histories=histories_at(character, time))
                           for character in _nearby_characters(s, born_location_id, time)],
        resident_names=_resident_names(s, born_location_id, time),
        world_names=list(s.scalars(common_query.character_names_select()).all()),
        meme_pool=meme_pool(s, _meme_categories(person)),
    )


def _hint_text(form: CharacterForm | None) -> str | None:
    if form is None:
        return None
    texts = [form.text or "", *(history.description for history in form.histories)]
    return "\n\n".join(text for text in texts if text.strip()) or None


def _birth_material(
    ai: AIClient, rng: random.Random, sources: BirthSources, time: Stamp, person: bool,
    parameters: CharacterParameterForm | None, name: str | None, kind: str | None, age: int | None,
    hint_name: str | None, hint_text: str | None, plot_text: str | None, elements: list[str] | None, draw_memes: bool,
) -> CharacterBirthMaterialSerialized:
    """`elements` を省けば、要るときにその場で筋書きから抜き出す。指定かプロットがあれば、要素は使わない。"""
    element = None
    if not hint_text and not plot_text:
        candidates = story_elements(ai, sources, time) if elements is None else elements
        element = rng.choice(candidates) if candidates else None
    return CharacterBirthMaterialSerialized(
        time=time,
        person=person,
        born_location=sources.born_location,
        stories=sources.stories,
        later_ideas=sources.later_ideas,
        element=element,
        memes=draw_from(rng, sources.meme_pool, _meme_categories(person)) if draw_memes else [],
        nearby_characters=sources.nearby_characters,
        resident_names=sources.resident_names,
        world_names=sources.world_names,
        parameters=parameters,
        name=name,
        kind=kind,
        age=age,
        hint_name=hint_name,
        hint_text=hint_text,
        plot_text=plot_text,
    )


def _content(
    ai: AIClient, material: CharacterBirthMaterialSerialized, request: str,
) -> PersonContentDraft | NonPersonContentDraft | None:
    draft_model: type[PersonContentDraft] | type[NonPersonContentDraft] = (
        PersonContentDraft if material.person else NonPersonContentDraft)
    decided = ai.generate(
        "\n".join([material.model_dump_json(indent=2),
                   f"古今表裏の凡例: {position_legend()}",
                   *([f"性格の段階: {'/'.join(PERSONALITY_LEVELS)}"] if material.person else []),
                   request]),
        draft_model,
        system=_PERSON_SYSTEM if material.person else _THING_SYSTEM, style_scope=StyleScope.CHARACTER)
    if decided is None:
        logger.warning("中身が得られなかった")
    return decided


def _history(items: Sequence[HistoryItemDraft], born_year: int, age: int) -> list[CharacterHistoryRow]:
    """同じ歳の節目は一行にまとめる。"""
    by_year: dict[int, list[str]] = {}
    for item in sorted(items, key=lambda item: item.age):
        if item.text.strip() and item.age <= age:
            by_year.setdefault(born_year + item.age, []).append(item.text.strip())
    # 知る相手を渡さないので、本人だけが知る行になる(節目には秘密が混じりうる。広めるなら知る相手を足す)
    return [CharacterHistoryRow(start=Stamp(year), description="\n".join(texts)) for year, texts in by_year.items()]


def _writing(fixed: Reconciled, memes: list[DrawnMeme], born_year: int, age: int, name: str | None) -> CharacterWriting:
    """芯は `text` に、ミームと行動原理はそれぞれの列に、来歴の節目は、その年から始まる行に置く。
    行動原理はミームどうしの関係なので、ミームが無ければ書かない。
    名前の無い一件(名前の空いた人物の芯を埋めるとき)は、仮置きを残して作者に名を決めてもらう(空文字で消すと文が欠ける)。"""
    def filled(text: str) -> str:
        return fill_name_placeholder(text, name) if name else text

    meme = "\n".join(f"- {drawn.position}: {drawn.text}" for drawn in memes) or None
    principle = filled(fixed.principle) if memes and fixed.principle else None
    rows = _history(fixed.history, born_year, age)
    for row in rows:
        row.description = filled(row.description)
    return CharacterWriting(text=filled(fixed.text), meme=meme, principle=principle, histories=rows)


def _decided_parameters(content: PersonContentDraft, fixed: CharacterParameterForm) -> CharacterParameterValues:
    """AI が決めた年齢以外の値に、決まっている値を重ねる(決まっている値が勝つ)。"""
    parameters = CharacterParameterValues(
        sex=content.sex or None, height=round(content.height, 1), build=content.build or None,
        first_person=content.first_person or None, second_person=content.second_person or None,
        third_person=content.third_person or None, tone=content.tone or None, dialect=content.dialect or None,
        influence=content.influence, **content.personality.model_dump())
    overlay(parameters, fixed)
    return parameters


def _person_age(content: PersonContentDraft, plot_text: str | None) -> int:
    low, high = constants.SCENE_CHARACTER_AGE_RANGE if plot_text else constants.GENERATION_CHARACTER_AGE_RANGE
    return min(max(content.age, low), high)


def character_content(
    ai: AIClient, rng: random.Random, sources: BirthSources, time: Stamp, person: bool, form: CharacterForm | None,
    plot_text: str | None = None, elements: list[str] | None = None,
) -> CharacterContent | None:
    """`form` は下書き(GUI の欄の値)。名前・説明は核として AI に渡し、性格・口調・種別・生年は決まった値として使う。
    `plot_text` はこの人物を登場させる話のプロット。生年が決まっていなければ、その役どころに合う年齢を AI に決めさせる。
    `elements` は筋書きから抜き出した立場(`story_elements`。省けば要るときに抜き出す)。中身が得られなければ None。"""
    if form:
        check_period(form.start, form.end, "人物")
    fixed = form.parameters[0] if form and form.parameters else CharacterParameterForm()
    fixed_kind = form.kind if form and form.kind and form.kind != CHARACTER_KIND_PERSON else None
    fixed_age = max(0, years_between(form.start, time)) if form and form.start is not None else None
    material = _birth_material(
        ai, rng, sources, time, person, fixed if person else None,
        None, None if person else fixed_kind, fixed_age, form.name if form else None, _hint_text(form), plot_text,
        elements, draw_memes=True)
    subject = "人物" if person else "対象"
    content = _content(ai, material, f"この場所に自然な{subject}を1件、決める。")
    if content is None:
        return None

    if isinstance(content, PersonContentDraft):
        kind = CHARACTER_KIND_PERSON
        age = _person_age(content, plot_text)
        parameters = _decided_parameters(content, fixed)
    else:
        age = content.age
        # 人物以外の対象は名字・体格・口調を持たず、性格はどの軸も「並」
        parameters = CharacterParameterValues()
        kind = fixed_kind or (content.kind if content.kind in constants.NON_PERSON_KINDS
                              else rng.choice(constants.NON_PERSON_KINDS))
    return CharacterContent(
        material=material, content=content, kind=kind, age=fixed_age if fixed_age is not None else age,
        parameters=parameters)


def character_creation(
    ai: AIClient, rng: random.Random, decided: CharacterContent, ideas: IdeaContextMaterial, born_location_id: int | None,
    form: CharacterForm | None,
) -> CharacterCreation:
    """`ideas` は中身の説明(`decided.content.text`)の語をアイデアと照らしたもの。設定・世界と検めて名付ける。"""
    material = decided.material
    person = material.person
    parameters = decided.parameters
    fixed = reconciled(ai, material, decided.kind, decided.age, decided.content, ideas)
    chosen = (looks(ai, rng, LooksMaterial(
        time=material.time, age=decided.age, sex=parameters.sex, height=parameters.height, build=parameters.build,
        text=fixed.text, history=list(fixed.history), born_location=material.born_location, hint_text=material.hint_text,
    )) if person else Looks(marks=[]))
    fixed = Reconciled(text=fixed.text, principle=fixed.principle, history=[*fixed.history, *chosen.history()])
    draft = named(ai, rng, CharacterNameMaterialSerialized(
        kind=decided.kind, text=fixed.text, age=decided.age, parameters=parameters if person else None,
        born_location=material.born_location, memes=[drawn.text for drawn in material.memes],
        principle=fixed.principle or None, avoided_names=material.resident_names,
        used_names=material.world_names, hint_name=form.name if form else None,
    ), person)
    subject = "人物" if person else "対象"
    name = draft.name if draft is not None else (form.name if form and form.name else subject)
    if isinstance(draft, PersonNameDraft):
        parameters.family_name = parameters.family_name or draft.family_name or None

    birth = form.start if form and form.start is not None else Stamp(material.time.year - decided.age)
    writing = _writing(fixed, material.memes, birth.year, decided.age, name)
    # 装いは列で持たず、来歴の行を一つ持つ装いのスキルで物ごとに持つ。身に着けた時が分からない物は生んだ年の年だけにする
    # (生んだ時刻にすると、人物には「ついさっき」身に着けた物に見える。`character/time_sense.py`)。跡は負った年から
    worn = [WornCreation(name=thing.name, text=fill_name_placeholder(thing.origin, name), history=CharacterSkillHistoryRow(
        start=Stamp(birth.year + thing.age if thing.age is not None else material.time.year),
        description=fill_name_placeholder(thing.look, name))) for thing in chosen.worn()]

    location_label = (f"{material.born_location.name}(id={material.born_location.id})" if material.born_location else "不明")
    logger.info(f"{material.time} 生成: {name} 種別={decided.kind} 出自={location_label} 年齢={decided.age}\n"
                f"    筋書きの要素: {material.element or '(無し)'}\n"
                + "".join(f"    ミーム: {drawn.position}: {drawn.text}\n" for drawn in material.memes))
    return CharacterCreation(
        name=name,
        reading=(draft.reading.strip() or None) if draft is not None and has_kanji(name) else None,
        kind=decided.kind,
        writing=writing,
        worn=worn,
        main_character=bool(form and form.main_character),
        parameters=parameters,
        birth=birth,
        # 死は先の出来事なので、主要人物に決めて渡したときだけ持たせる(サブキャラクターには持たせない)
        end=form.end if form and form.main_character else None,
        born_location_id=born_location_id,
    )


def save_character(s: Session, creation: CharacterCreation) -> Character:
    record = Character(
        name=creation.name,
        reading=creation.reading,
        kind=creation.kind,
        text=creation.writing.text,
        meme=creation.writing.meme,
        principle=creation.writing.principle,
        main_character=creation.main_character,
        end=creation.end,
        start=creation.birth,
        # 生まれた時点で決める値なので、初めから効く一行だけを持つ
        parameters=[parameter_row(creation.parameters, None)],
    )
    record.histories = replaced_histories([], creation.writing.histories, CharacterHistory, owner=record)
    s.add(record)
    s.flush()
    for thing in creation.worn:
        s.add(CharacterSkill(character_id=record.id, kind=OUTFIT_KIND, name=thing.name, text=thing.text,
                             histories=replaced_histories([], [thing.history], CharacterSkillHistory, owner=record)))
    if creation.born_location_id is not None:
        s.add(CharacterLocation(character_id=record.id, location_id=creation.born_location_id,
                                start=record.start, end=record.end))
    logger.info(f"足した: {record.name} id={record.id}")
    return record


def completion_target(s: Session, character_id: int) -> CompletionTarget:
    record = s.get_one(Character, character_id)
    if (record.text or "").strip():
        raise ValueError("text はすでに埋まっている")
    time = s.scalar(common_query.latest_time_select()) or record.start
    if time is None:
        raise ValueError("time が決められない(世界にまだ出来事が無く、record.start も空)")
    person = record.kind == CHARACTER_KIND_PERSON
    # 芯のほかに埋まっている列は、核として渡す(ミーム・行動原理は引き直さずにそのまま残す)
    written = [f"{label}: {value.strip()}" for label, value in (
        ("ミーム", record.meme), ("行動原理", record.principle), ("筋書き", record.plot))
        if value and value.strip()]
    return CompletionTarget(
        name=record.name, kind=record.kind, time=time, person=person,
        # locations は新しい順なので、末尾が生まれた場所
        born_location_id=record.locations[-1].location_id if record.locations else None,
        birth=record.start,
        parameters=parameters_at(record, time) if person else None,
        hint_text="\n".join(written) or None,
    )


def _target_age(target: CompletionTarget) -> int | None:
    return None if target.birth is None else max(0, years_between(target.birth, target.time))


def completion_content(
    ai: AIClient, rng: random.Random, target: CompletionTarget, sources: BirthSources,
) -> tuple[CharacterBirthMaterialSerialized, PersonContentDraft | NonPersonContentDraft]:
    """決まっている名前・属性(外見も)・出自と、埋まっているミーム・行動原理・筋書きを核に、説明と来歴だけを AI に書かせる。"""
    material = _birth_material(
        ai, rng, sources, target.time, target.person,
        None if target.parameters is None else CharacterParameterForm.model_validate(target.parameters, from_attributes=True),
        target.name,
        None if target.person else target.kind, _target_age(target), None, target.hint_text, None, None, draw_memes=False)
    subject = "人物" if target.person else "対象"
    content = _content(ai, material, f"この{subject}の説明を決める。")
    if content is None:
        raise ValueError("説明が得られなかった")
    return material, content


def completed_text(
    ai: AIClient, target: CompletionTarget, material: CharacterBirthMaterialSerialized,
    content: PersonContentDraft | NonPersonContentDraft, ideas: IdeaContextMaterial,
) -> CharacterWriting:
    # 生年の無い人物も、AI が決めた歳で来歴の年を割り出す(生年そのものは変えない)
    fixed_age = _target_age(target)
    age = fixed_age if fixed_age is not None else content.age
    fixed = reconciled(ai, material, target.kind, age, content, ideas)
    born_year = target.birth.year if target.birth is not None else target.time.year - age
    return _writing(fixed, material.memes, born_year, age, target.name)


def save_completed_text(s: Session, character_id: int, writing: CharacterWriting) -> Character:
    """芯を書き、来歴の節目は今の行に足す(同じ時刻の行があればその説明に書き足す)。ほかの列は変えない。"""
    record = s.get_one(Character, character_id)
    record.text = writing.text
    for row in writing.histories:
        if row.start is not None:
            add_history(record, row.start, row.description)
    s.flush()
    return record
