from collections.abc import Callable

from sqlalchemy import ColumnElement, Select
from sqlalchemy.orm import Session

from data_access_logic import constants
from data_access_logic.character import skills
from data_access_logic.character.histories import histories_at, rows_at
from data_access_logic.character.models import (
    NuanceLine,
    CastCandidateSerialized, CastingCandidateSerialized, CastSerialized, CharacterHistoryMaterial, CharacterRelationLine,
    CharacterSecrets, CharacterSkillMaterial, HistoryMaterial, MentionedSerialized, ParticipantSerialized,
)
from data_access_logic.character.nuances import nuances_at
from data_access_logic.character.parameters import parameters_at
from data_access_logic.event.summary import events_of
from data_access_logic.history_start import by_start
from data_access_logic.knowers import knower_names, knowers_at
from data_access_logic.query import common_query
from data_access_logic.query.period import Period, alive_at
from db.schema import Character, Event
from db.stamp import Stamp


def age_at(character: Character, time: Stamp) -> int | None:
    return None if character.start is None else years_between(character.start, time)


def years_between(born: Stamp, time: Stamp) -> int:
    """満の歳。"""
    return time.year - born.year - ((time.month, time.day) < (born.month, born.day))


def relations_at(
    s: Session, characters: list[Character], time: Stamp,
    period: Callable[[Period, Stamp], ColumnElement[bool]] = alive_at, viewer_id: int | None = None,
) -> list[CharacterRelationLine]:
    """`characters` のどれかが片側にいて、`time` に続いている(`period` に当たる)関係を、`time` までに起きた来歴だけを
    付けて返す。`viewer_id` を渡せば、その人物が知っている行だけにする(人物の目から読むとき。語り部と話を書く Claude の材料では渡さない)。

    関係の芯(`text`)は時期を限らないので、先のことは来歴の行に書けば、それより前の話・人物役には渡らない。
    """
    rows = s.scalars(common_query.character_relations_at_select(
        [character.id for character in characters], time, period, viewer_id)).all()
    return [
        CharacterRelationLine(
            character_1=row.character_1, character_2=row.character_2, relation=row.relation, called=row.called, text=row.text,
            histories=sorted((history for history in row.histories if history.covers(time)), key=by_start),
            end=row.end)
        for row in rows
    ]


def _recent_events_select(character: Character, time: Stamp) -> Select[Event]:
    return common_query.events_of_character_select(character.id, until=time, limit=constants.EPISODE_CHARACTER_EVENT_LIMIT)


def cast_of(s: Session, characters: list[Character], time: Stamp) -> list[CastSerialized]:
    """出来事の要約はそのときのまま読む(作り直さない)。"""
    return [
        CastSerialized(
            character=character,
            age=age_at(character, time),
            parameters=parameters_at(character, time),
            histories=histories_at(character, time),
            recent_events=list(reversed(events_of(s, _recent_events_select(character, time)))),
            nuances=[NuanceLine.model_validate(row) for row in nuances_at(s, character.id, time)],
        )
        for character in characters
    ]


def secrets_at(s: Session, character: Character, time: Stamp) -> CharacterSecrets:
    history_rows = rows_at(character, time)
    skill_rows = [(skill, rows) for skill in skills.techniques_of(s, character.id) if (rows := skills.rows_at(skill, time))]
    names = knower_names(s, [row.knowers for row in [*history_rows, *(row for _, rows in skill_rows for row in rows)]])
    return CharacterSecrets(
        histories=[CharacterHistoryMaterial(start=row.start, kind=row.kind, description=row.description,
                                            knowers=knowers_at(names, row.knowers, time)) for row in history_rows],
        outfit=skills.outfit_at(s, character, time),
        skills=[CharacterSkillMaterial(name=skill.name, text=skill.text, histories=[
            HistoryMaterial(start=row.start, description=row.description, knowers=knowers_at(names, row.knowers, time))
            for row in rows]) for skill, rows in skill_rows],
    )


def mentioned_of(characters: list[Character], time: Stamp) -> list[MentionedSerialized]:
    return [
        MentionedSerialized(character=character, age=age_at(character, time), parameters=parameters_at(character, time),
                            histories=histories_at(character, time))
        for character in characters
    ]


def candidate_at(character: Character, time: Stamp) -> CastCandidateSerialized:
    """来歴は渡さないので読まない。"""
    return CastCandidateSerialized(character=character, age=age_at(character, time), parameters=parameters_at(character, time),
                                   histories=[])


def casting_candidate_at(character: Character, time: Stamp) -> CastingCandidateSerialized:
    return CastingCandidateSerialized(character=character, age=age_at(character, time))


def _participant_events_select(character: Character, time: Stamp) -> Select[Event]:
    return common_query.events_of_character_select(character.id, until=time, limit=constants.RECENT_EVENT_LIMIT)


def participant_event_ids(s: Session, characters: list[Character], time: Stamp) -> list[int]:
    """`participants_at` が要約で渡す出来事(要約を揃えておく出来事)。"""
    return [event.id for character in characters
            for event in s.scalars(_participant_events_select(character, time)).all()]


def participants_at(s: Session, characters: list[Character], time: Stamp) -> list[ParticipantSerialized]:
    """出来事の要約はそのときのまま読む(作り直さない)。癖と思い込みは、記録の段が増減を id で指せるように渡す。"""
    return [
        ParticipantSerialized(
            character=character,
            age=age_at(character, time),
            parameters=parameters_at(character, time),
            histories=histories_at(character, time),
            relations=relations_at(s, [character], time),
            recent_events=events_of(s, _participant_events_select(character, time)),
            nuances=[NuanceLine.model_validate(row) for row in nuances_at(s, character.id, time)],
        )
        for character in characters
    ]
