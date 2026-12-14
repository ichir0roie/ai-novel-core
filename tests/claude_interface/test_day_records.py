"""人物モードの一日の記録を、毎日行として積まずに整理して入れる(続いている出来事を延ばす・最近の思いの強さを直す)。"""
from sqlalchemy import select

from data_access_logic.character.motivations import apply_changes
from data_access_logic.character.record import MotivationChange
from data_access_logic.expansion.act_models import DayOutcomeDraft, DaySaveForm
from data_access_logic.expansion.acting import continuing_events, save_day
from db.expansion_scope import expanding
from db.schema import CharacterMotivation, Event, EventCharacter, Expansion, get_env_session
from db.stamp import Stamp

_DAY1, _DAY2, _DAY3 = (Stamp.parse(f"1201/03/0{day}") for day in (1, 2, 3))


def _outcome(text: str, continues: int | None = None, ids: list[int] | None = None) -> DayOutcomeDraft:
    return DayOutcomeDraft(event_name="空き地で待つ日々", event_text=text, character_ids=ids or [],
                           character_moves=[], nuance_changes=[], ideas=[], new_characters=[], motivation_changes=[],
                           continues_event_id=continues)


def _save(world, outcome: DayOutcomeDraft, time: Stamp, end: Stamp, participant_ids: list[int]) -> int:
    # 人物モードの一日は展開の中で入る(続いている出来事は展開で足したものだけを延ばす)
    with get_env_session() as s, s.begin():
        expansion = Expansion(mode="character", actor_id=world.character_ids[0], time=time)
        s.add(expansion)
        s.flush()
        expansion_id = expansion.id
    with expanding(expansion_id), get_env_session() as s, s.begin():
        saved = save_day(s, DaySaveForm(actor_id=world.character_ids[0], time=time, end=end,
                                        location_id=world.location_id, participant_ids=participant_ids,
                                        destinations=[], outcome=outcome))
        return saved.event.id


def test_a_repeated_day_extends_the_continuing_event(world):
    taro, hanako = world.character_ids
    first = _save(world, _outcome("空き地で子どもを待った"), _DAY1, _DAY2, [])
    with get_env_session() as s:
        assert [event.id for event in continuing_events(s, taro, _DAY2)] == [first]
        # 前の日に終わっていない出来事だけ(その日より後に始まる・前の日で切れた出来事は続けない)
        assert continuing_events(s, taro, _DAY3) == []

    second = _save(world, _outcome("空き地で子どもを待つ日が続いた。二日目は花子が来た", continues=first, ids=[hanako]),
                   _DAY2, _DAY3, [hanako])

    assert second == first
    with get_env_session() as s:
        event = s.get_one(Event, first)
        assert (event.time, event.end) == (_DAY1, _DAY3)
        assert event.text == "空き地で子どもを待つ日が続いた。二日目は花子が来た"
        linked = s.scalars(select(EventCharacter.character_id).where(EventCharacter.event_id == first)).all()
        assert sorted(linked) == sorted([taro, hanako])




def test_recent_ai_motivation_changes_strength_in_place(world):
    taro = world.character_ids[0]
    with get_env_session() as s, s.begin():
        [row] = apply_changes(s, [MotivationChange(character_id=taro, motivation_id=None, strength=2, text="空き地へ通いたい")],
                              [taro], _DAY1)
        row_id = row.id
    with get_env_session() as s, s.begin():
        # 生まれて数日のうちの揺れは、行を積まずに強さを直す
        apply_changes(s, [MotivationChange(character_id=taro, motivation_id=row_id, strength=3, text=None)], [taro], _DAY3)
    with get_env_session() as s:
        rows = s.scalars(select(CharacterMotivation).where(CharacterMotivation.character_id == taro,
                                                           CharacterMotivation.text == "空き地へ通いたい")).all()
        assert [(row.id, row.strength, row.end) for row in rows] == [(row_id, 3, None)]
    later = Stamp.parse("1201/04/01")
    with get_env_session() as s, s.begin():
        # 日がたってからの変化は、前の行を終えて新しい行を足す
        apply_changes(s, [MotivationChange(character_id=taro, motivation_id=row_id, strength=4, text=None)], [taro], later)
    with get_env_session() as s:
        rows = s.scalars(select(CharacterMotivation).where(CharacterMotivation.character_id == taro,
                                                           CharacterMotivation.text == "空き地へ通いたい")
                         .order_by(CharacterMotivation.start)).all()
        assert [(row.strength, row.end) for row in rows] == [(3, later), (4, None)]


def test_a_new_thought_with_the_same_text_does_not_stack(world):
    taro = world.character_ids[0]
    text = "川べりで石を拾いたい"
    with get_env_session() as s, s.begin():
        [row] = apply_changes(s, [MotivationChange(character_id=taro, motivation_id=None, strength=2, text=text),
                                  MotivationChange(character_id=taro, motivation_id=None, strength=3, text=text)],
                              [taro], _DAY1)
        row_id = row.id
    with get_env_session() as s, s.begin():
        # id を指さずに同じ文を返しても、効いている行の強さの変化になる
        apply_changes(s, [MotivationChange(character_id=taro, motivation_id=None, strength=4, text=f" {text} ")],
                      [taro], _DAY3)
    with get_env_session() as s:
        rows = s.scalars(select(CharacterMotivation).where(CharacterMotivation.character_id == taro,
                                                           CharacterMotivation.text == text)).all()
        assert [(row.id, row.strength, row.end) for row in rows] == [(row_id, 4, None)]


def test_restating_a_thought_continues_it_with_the_new_text(world):
    taro = world.character_ids[0]
    with get_env_session() as s, s.begin():
        [row] = apply_changes(s, [MotivationChange(character_id=taro, motivation_id=None, strength=3, text="祭りで太鼓を叩きたい")],
                              [taro], _DAY1)
        row_id = row.id
    later = Stamp.parse("1201/04/01")
    with get_env_session() as s, s.begin():
        apply_changes(s, [MotivationChange(character_id=taro, motivation_id=row_id, strength=3,
                                           text="祭りで太鼓を叩いて、置いていった兄を見返したい")], [taro], later)
    with get_env_session() as s:
        assert s.get_one(CharacterMotivation, row_id).end == later
        [restated] = s.scalars(select(CharacterMotivation).where(
            CharacterMotivation.character_id == taro, CharacterMotivation.text == "祭りで太鼓を叩いて、置いていった兄を見返したい")).all()
        assert (restated.start, restated.strength, restated.end) == (later, 3, None)
