#!/usr/bin/env python3
"""章の本文を通して何度も出てくる言い回し・しぐさを、多くの話に出る順に並べる。db だけで読み、AI は使わず文字の並びを数える。

    FindRepeatedPhrases(story_id=3).show()

地の文だけを数える(セリフの口ぐせは人物の口調なので外す)。人物・場所・アイデア・群れの名前を含む並びと、
「立っている」のように語一つに文法の字が続くだけの並びは落とす。活用の違いは頭の共通の所(「顔を上げ」)でまとまる。
"""
from __future__ import annotations

import re
from collections import defaultdict

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.entrypoint import SessionEntrypoint
from data_access_logic.query import common_query
from db.ruby import KANJI, without_ruby
from db.schema import Character, Episode, Idea, Location, Plot, SocialGroup

_MIN_LENGTH = 4
_EXCERPT_MARGIN = 18
# 一つ伸ばしても出る数がこの割合を保つなら、伸ばした方を一つの言い回しとみなす
_KEEP_RATIO = 0.8
_DIALOGUE = re.compile(r"「[^」\n]*」?|『[^』\n]*』?")
_CLAUSE = re.compile(r"[^。！？!?\n「」『』（）…―—、\s]+")
_WORD = rf"[{KANJI}ァ-ヴー]"
_IS_WORD = re.compile(_WORD)
# 語が二つあるか、「語を…」の形
_PHRASE = re.compile(rf"{_WORD}+[ぁ-ん]+{_WORD}|{_WORD}+を[ぁ-ん]{{2}}")


class PhraseUse(BaseModel):
    episode_id: int
    title: str
    # この話に出る数
    count: int
    # この話で初めて出る所の前後
    excerpt: str


class RepeatedPhrase(BaseModel):
    phrase: str
    count: int
    episode_count: int
    uses: list[PhraseUse]


class RepeatedPhrases(BaseModel):
    # 数えた、本文のある話の数
    episode_count: int
    phrases: list[RepeatedPhrase]


# 出た所: 話の番号と、その話の文の中の位置
type _Place = tuple[int, int]


class FindRepeatedPhrases(SessionEntrypoint):
    def __init__(self, story_id: int, min_episodes: int = 4, limit: int = 100):
        self.story_id = story_id
        self.min_episodes = max(2, min_episodes)
        self.limit = limit

    def execute(self, s: Session) -> RepeatedPhrases:
        episodes = s.execute(
            select(Episode.id, Plot.name, Episode.main_text).join(Plot, Episode.plot_id == Plot.id)
            .where(Plot.story_id.in_(common_query.descendant_story_ids(s, self.story_id)), Episode.letters > 0)
            .order_by(Plot.start.asc().nulls_last(), Episode.id)).all()
        # セリフは、位置をずらさないよう同じ長さの改行に置き換える
        texts = [_DIALOGUE.sub(lambda match: "\n" * len(match[0]), without_ruby(episode.main_text)) for episode in episodes]
        found = self._phrases(texts, _names(s))
        phrases = []
        for phrase, places in found[:self.limit]:
            by_episode: dict[int, list[int]] = defaultdict(list)
            for index, at in places:
                by_episode[index].append(at)
            phrases.append(RepeatedPhrase(
                phrase=phrase, count=len(places), episode_count=len(by_episode),
                uses=[PhraseUse(episode_id=episodes[index].id, title=episodes[index].name, count=len(ats),
                                excerpt=_excerpt(texts[index], ats[0], len(phrase)))
                      for index, ats in sorted(by_episode.items())]))
        return RepeatedPhrases(episode_count=len(episodes), phrases=phrases)

    def _phrases(self, texts: list[str], names: re.Pattern[str] | None) -> list[tuple[str, list[_Place]]]:
        seeds: dict[str, list[_Place]] = defaultdict(list)
        ends: dict[_Place, int] = {}
        for index, text in enumerate(texts):
            for clause in _CLAUSE.finditer(text):
                for at in range(clause.start(), clause.end() - _MIN_LENGTH + 1):
                    # 語の途中から始まる並びは数えない
                    if _IS_WORD.match(text[at]) and (at == clause.start() or not _IS_WORD.match(text[at - 1])):
                        seeds[text[at:at + _MIN_LENGTH]].append((index, at))
                        ends[index, at] = clause.end()
        found = []
        pending = [(seed, places) for seed, places in seeds.items() if self._is_common(places)]
        while pending:
            phrase, places = pending.pop()
            longer: dict[str, list[_Place]] = defaultdict(list)
            for index, at in places:
                if at + len(phrase) < ends[index, at]:
                    longer[texts[index][at + len(phrase)]].append((index, at))
            kept = [(phrase + letter, each) for letter, each in longer.items() if self._is_common(each)]
            if any(len(each) >= len(places) * _KEEP_RATIO for _, each in kept) or not _PHRASE.search(phrase):
                pending += kept
            elif names is None or not names.search(phrase):
                found.append((phrase, places))
        found.sort(key=lambda item: (-len({index for index, _ in item[1]}), -len(item[1]), item[0]))
        return _without_parts(found)

    def _is_common(self, places: list[_Place]) -> bool:
        return len(places) >= self.min_episodes and len({index for index, _ in places}) >= self.min_episodes


def _without_parts(found: list[tuple[str, list[_Place]]]) -> list[tuple[str, list[_Place]]]:
    """ほかの言い回しの後ろの部分でしかないもの(「端から端まで」に対する「端まで…」)を落とす。"""
    longest = sorted(found, key=lambda item: -len(item[0]))
    covered: set[_Place] = set()
    parts = set()
    for phrase, places in longest:
        if sum(place in covered for place in places) >= len(places) * _KEEP_RATIO:
            parts.add(phrase)
        covered.update((index, at + offset) for index, at in places for offset in range(1, len(phrase)))
    return [item for item in found if item[0] not in parts]


def _names(s: Session) -> re.Pattern[str] | None:
    names = {part for column in (Character.name, Location.name, Idea.name, SocialGroup.name)
             for name in s.scalars(select(column)) for part in re.split(r"[・\s=＝（）()]", name or "") if len(part) >= 2}
    return re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True)))) if names else None


def _excerpt(text: str, at: int, length: int) -> str:
    return " ".join(text[max(0, at - _EXCERPT_MARGIN):at + length + _EXCERPT_MARGIN].split())
