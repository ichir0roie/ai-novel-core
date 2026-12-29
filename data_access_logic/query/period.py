#!/usr/bin/env python3
from __future__ import annotations

from sqlalchemy import ColumnElement, and_, or_

from db.schema import (
    Character, CharacterLocation, CharacterRelation, IdeaHistory, Location, SocialGroup, SocialGroupMember,
    SocialGroupNorm, SocialGroupNormCharacter, SocialGroupParent, SocialGroupTie, SocialGroupView,
)
from db.stamp import Stamp

Period = (type[Character] | type[CharacterLocation] | type[CharacterRelation] | type[IdeaHistory] | type[Location]
          | type[SocialGroup] | type[SocialGroupParent] | type[SocialGroupMember] | type[SocialGroupNorm]
          | type[SocialGroupNormCharacter] | type[SocialGroupTie] | type[SocialGroupView])


def alive_at(model: Period, time: Stamp) -> ColumnElement[bool]:
    """期間(`start` 〜 `end`)に `time` が入る行。空の端は限りが無く、`end` の時刻そのものはもう入らない。"""
    return and_(or_(model.start.is_(None), model.start <= time),
                or_(model.end.is_(None), model.end > time))


def dated_alive_at(model: Period, time: Stamp) -> ColumnElement[bool]:
    """`alive_at` のうち、始まりの決まった行。人物役・語り部が読む行は、いつからか決まっていないものを読ませない。"""
    return and_(model.start.is_not(None), alive_at(model, time))


def dated_ended_at(model: Period, time: Stamp) -> ColumnElement[bool]:
    """`time` までに終わった行。始まりの決まっていない行は、`dated_alive_at` と同じく読ませない。"""
    return and_(model.start.is_not(None), model.end.is_not(None), model.end <= time)
