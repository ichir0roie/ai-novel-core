"""本文に出る名前に、db の「読み」からルビを付ける。文を組むだけで、db には書かない。"""
from __future__ import annotations

import re

from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from data_access_logic.query import common_query
from db.ruby import KANJI, RUBY, ruby_text
from db.schema import Character, Episode, Idea, Location, SocialGroup

# 名前と読みを持つ表。同じ名前の行が並ぶときは、読みが割れていなければどの行でも同じ
_NAMED_MODELS = (Character, SocialGroup, Location, Idea)
# 一字の名前は、ほかの語の一部に当たりすぎる
_MIN_NAME_LETTERS = 2
_HAS_KANJI = re.compile(rf"[{KANJI}]")


class RubyWord(BaseModel):
    name: str
    reading: str


class RubyConflict(BaseModel):
    """読みの違う行が同じ名前で並んでいて、どちらの読みか決められない名前。"""

    name: str
    readings: list[str]


class RubiedText(BaseModel):
    # ルビを付けた本文。まだ db には書いていない
    text: str
    # ルビを付けた名前(本文に出る順)
    added: list[RubyWord]
    conflicts: list[RubyConflict]


def readings_in_story(s: Session, story_id: int) -> dict[str, list[str]]:
    """作品の木(と、作品に結んでいない行)の、漢字の入った名前ごとの読み。"""
    story_ids = common_query.world_story_ids(s, story_id)
    readings: dict[str, list[str]] = {}
    for model in _NAMED_MODELS:
        for name, reading in s.execute(
                select(model.name, model.reading)
                .where(model.name.is_not(None), model.reading.is_not(None),
                       or_(model.story_id.is_(None), model.story_id.in_(story_ids))).order_by(model.id)).all():
            assert name is not None and reading is not None
            name, reading = name.strip(), reading.strip()
            if len(name) < _MIN_NAME_LETTERS or not reading or not _HAS_KANJI.search(name):
                continue
            known = readings.setdefault(name, [])
            if reading not in known:
                known.append(reading)
    return readings


def rubied(text: str, readings: dict[str, list[str]]) -> RubiedText:
    """名前ごとに、本文で最初に出る所へ一度だけルビを付ける。すでにルビの付いた名前には付けない。
    前後に漢字が続く所は別の語の一部(「影堂家」の「影堂」)かもしれないので飛ばし、次に出る所に付ける。"""
    if not readings:
        return RubiedText(text=text, added=[], conflicts=[])
    done = {match["base"] or match["kanji"] for match in RUBY.finditer(text)}
    # 長い名前から当てる(「影堂の頭」と「影堂」が両方あるとき、「影堂の頭」の中の「影堂」に付けない)
    names = "|".join(re.escape(name) for name in sorted(readings, key=len, reverse=True))
    # ルビの付いた所は丸ごと読み飛ばす
    pattern = re.compile(rf"(?P<rubied>{_ungrouped(RUBY.pattern)})|(?<![{KANJI}])(?P<name>{names})(?![{KANJI}])")
    added: list[RubyWord] = []
    conflicts: dict[str, RubyConflict] = {}

    def replaced(match: re.Match[str]) -> str:
        name = match["name"]
        if name is None or name in done:
            return match[0]
        if len(readings[name]) > 1:
            conflicts[name] = RubyConflict(name=name, readings=readings[name])
            return match[0]
        done.add(name)
        added.append(RubyWord(name=name, reading=readings[name][0]))
        return ruby_text(name, readings[name][0])

    return RubiedText(text=pattern.sub(replaced, text), added=added, conflicts=list(conflicts.values()))


def _ungrouped(pattern: str) -> str:
    return re.sub(r"\(\?P<\w+>", "(?:", pattern)


def rubied_episode(s: Session, episode_id: int, text: str | None) -> RubiedText:
    episode = common_query.get_row(s, Episode, episode_id)
    return rubied(episode.main_text if text is None else text, readings_in_story(s, episode.story_id))
