"""本文に出る名前に、db の「読み」からルビを付ける。ルビは本文(`episode.main_text`)に書き込んで持つ。

付けるのは本文を確定するとき(`ReviseEpisode`)と頼まれたとき(`AddRuby`)だけ。保存のたびに付けると、消したルビが戻る。"""
from __future__ import annotations

import logging
import re

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from data_access_logic.material import NameReading
from data_access_logic.query import common_query
from db.ruby import KANJI, RUBY, has_kanji, ruby_text
from db.schema import Character, Idea, Location, SocialGroup

logger = logging.getLogger(__name__)

# 名前と読みを持つ表。同じ名前の行が並ぶときは、読みが割れていなければどの行でも同じ
_NAMED_MODELS = (Character, SocialGroup, Location, Idea)
# 一字の名前は、ほかの語の一部に当たりすぎる
_MIN_NAME_LETTERS = 2


def readings_in_story(s: Session, story_id: int) -> dict[str, str]:
    """作品の木(と、作品に結んでいない行)の、漢字の入った名前の読み。同じ名前で読みの割れた行は、どちらか決められないので外す。"""
    story_ids = common_query.world_story_ids(s, story_id)
    readings: dict[str, set[str]] = {}
    for model in _NAMED_MODELS:
        for name, reading in s.execute(
                select(model.name, model.reading)
                .where(model.name.is_not(None), model.reading.is_not(None),
                       or_(model.story_id.is_(None), model.story_id.in_(story_ids)))).all():
            assert name is not None and reading is not None
            name, reading = name.strip(), reading.strip()
            if len(name) >= _MIN_NAME_LETTERS and reading and has_kanji(name):
                readings.setdefault(name, set()).add(reading)
    for name, split in readings.items():
        if len(split) > 1:
            logger.warning("「%s」の読みが割れているのでルビを付けない: %s", name, "、".join(sorted(split)))
    return {name: split.pop() for name, split in readings.items() if len(split) == 1}


def name_readings(s: Session, story_id: int, text: str) -> list[NameReading]:
    """文に出る名前の読み。登場人物がまだ知らない群れ・アイデアは材料に行ごと載らず、読み違えるので、読みだけを渡す。"""
    readings = readings_in_story(s, story_id)
    if not readings:
        return []
    return [NameReading(name=name, reading=readings[name])
            for name in dict.fromkeys(re.findall(_any_name(readings), text))]


def _any_name(readings: dict[str, str]) -> str:
    """どれかの名前に当たる正規表現。長い名前から当てる(「影堂の頭」と「影堂」が両方あるとき、「影堂の頭」の中の「影堂」に当てない)。"""
    return "|".join(re.escape(name) for name in sorted(readings, key=len, reverse=True))


def rubied(text: str, readings: dict[str, str]) -> str:
    """名前ごとに、本文で最初に出る所へ一度だけルビを付ける。本文にもうあるルビは残し、その名前には付けない。
    前後に漢字が続く所は別の語の一部(「影堂家」の「影堂」)かもしれないので飛ばし、次に出る所に付ける。"""
    if not readings:
        return text
    done = {match["base"] or match["kanji"] for match in RUBY.finditer(text)}
    # ルビの付いた所は丸ごと読み飛ばす
    pattern = re.compile(rf"(?P<rubied>{_ungrouped(RUBY.pattern)})|(?<![{KANJI}])(?P<name>{_any_name(readings)})(?![{KANJI}])")

    def replaced(match: re.Match[str]) -> str:
        name = match["name"]
        if name is None or name in done:
            return match[0]
        done.add(name)
        return ruby_text(name, readings[name])

    return pattern.sub(replaced, text)


def _ungrouped(pattern: str) -> str:
    return re.sub(r"\(\?P<\w+>", "(?:", pattern)


def rubied_in_story(s: Session, story_id: int, text: str) -> str:
    return rubied(text, readings_in_story(s, story_id)) if text else ""
