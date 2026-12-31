#!/usr/bin/env python3
"""アイデアの検索。一段目に、語と同じ名前・呼び名のアイデア(直接の当たり)を引き、あればそれだけを使う。
無ければ、語が名前・呼び名に入っているか(部分一致)と、語と行の意味の近さ(埋め込み)を合わせて引く。

意味の近さは、探す語の問いのベクトル(`QueryVectors`。流れ・画面の SSR が作る)を渡されたときだけ比べる。渡されなければ、
名前と本文の部分一致だけで引く(API の Lambda は埋め込みを作れない)。
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic import constants
from data_access_logic.ai_client import AIClient
from data_access_logic.idea.models import IdeaHit, IdeaDraft, IdeaDraftsByAI, QueryVectors, normalized, unique_ideas
from data_access_logic.query import common_query, dictionary_query
from db import story_scope
from db.schema import Character, EmbeddingPart, Idea, Location, SocialGroup
from db.stamp import Stamp

logger = logging.getLogger(__name__)

# 埋め込みが無いときに、本文にだけ語が入っていたアイデアに付ける点
_TEXT_SCORE = 0.5

_SYSTEM = """\
渡す文から、世界の設定資料(用語集)と照らし合わせるべき語を抜き出す。
- 抜き出すのは、その世界に固有の、または世界の設定に関わる語(技術・道具・現象・病や体質・制度・身分・種族・組織の種類・信仰・歴史上の出来事・作中の呼び名など)。
- 人名と固有の場所の名前、設定上の意味を帯びていない日常の語は抜き出さない。
- 文が語として出さずに描いている設定上の事柄(症状の描写なら、その原因の体質や病)も、その事柄を指す語を keyword にしてよい。"""


def keywords_of(text: str, ai: AIClient) -> list[IdeaDraft]:
    """`text` から、アイデアと照らす語を AI に挙げさせる。答えなければ空。"""
    if not (text or "").strip():
        return []
    decided = ai.generate(
        f"{text}\n\nこの文から、設定資料と照らし合わせる語を挙げる。",
        IdeaDraftsByAI, system=_SYSTEM, style_scope=None)
    if decided is None:
        return []
    keywords = unique_ideas([IdeaDraft.model_validate(idea) for idea in decided.ideas])
    logger.info("語を挙げた: " + "、".join(f"{draft.keyword}({draft.kind})" for draft in keywords))
    return keywords


def _kana_swapped(text: str) -> str:
    swapped = []
    for char in text:
        code = ord(char)
        if 0x3041 <= code <= 0x3096:
            swapped.append(chr(code + 0x60))
        elif 0x30A1 <= code <= 0x30F6:
            swapped.append(chr(code - 0x60))
        else:
            swapped.append(char)
    return "".join(swapped)


def spellings(word: str) -> list[str]:
    """ひらがな・カタカナを入れ替えた書き方も含める。"""
    word = normalized(word)
    return list(dict.fromkeys(spelling for spelling in (word, _kana_swapped(word)) if spelling))


def _contains(haystack: str | None, needle: str) -> bool:
    return needle.casefold() in normalized(haystack).casefold()


def _partial(spelled: list[str]) -> bool:
    # 一字の語(「翼」「酒」)は、名前・本文に含むものが多すぎて語の指す事柄から外れる
    return len(spelled[0]) >= constants.IDEA_PARTIAL_MIN_LETTERS


def _names(idea: Idea) -> list[str]:
    # 場所・時代を問わず、作中の呼び名(idea_history)にも本質と同じ強さで当たる
    return [idea.name, *(history.name for history in idea.histories)]


def _exact_hit(idea: Idea, spelled: list[str]) -> bool:
    return any(normalized(name).casefold() == spelling.casefold() for name in _names(idea) for spelling in spelled)


def _name_hit(idea: Idea, spelled: list[str]) -> bool:
    if not _partial(spelled):
        return _exact_hit(idea, spelled)
    return any(_contains(name, spelling) for name in _names(idea) for spelling in spelled)


def _text_hit(idea: Idea, spelled: list[str]) -> bool:
    return any(_contains(text, spelling) for text in [idea.text, *(history.detail or "" for history in idea.histories)]
               for spelling in spelled)


def proper_names(s: Session, words: list[str]) -> set[str]:
    """`words` のうち、人物・場所・群れの名前と同じもの。アイデアではなくその行を指す。"""
    if not words:
        return set()
    found = {*s.scalars(select(Character.name).where(Character.name.in_(words))),
             *s.scalars(select(Location.name).where(Location.name.in_(words))),
             *s.scalars(select(SocialGroup.name).where(SocialGroup.name.in_(words)))}
    return {name for name in found if name is not None}


def vectors_by_keyword(keywords: list[IdeaDraft], query_vectors: QueryVectors | None) -> dict[str, list[float]]:
    if query_vectors is None:
        return {}
    if len(query_vectors.vectors) != len(keywords):
        raise ValueError(f"問いのベクトルの数が語の数と合わない(語 {len(keywords)} 件、ベクトル {len(query_vectors.vectors)} 件)")
    found: dict[str, list[float]] = {}
    for draft, vector in zip(keywords, query_vectors.vectors):
        found.setdefault(draft.keyword, vector)
    return found


def search(
    s: Session, keywords: list[IdeaDraft], location_id: int | None = None, time: Stamp | None = None,
    limit: int | None = None, names_only: bool = False, query_vectors: QueryVectors | None = None,
    custom_stamp_id: int | None = None, with_maybe: bool = False,
) -> list[IdeaHit]:
    """語で引いたアイデアを、点の高い順に返す。点は、当たった語のうち一番いい語の点。

    語ごとに、一段目に名前・呼び名が語と同じアイデアを引き、あればそれだけに `IDEA_NAME_SCORE` を付けて次の語へ進む。
    語が人物・場所・群れの名前と同じなら、それが直接の当たりなので、アイデアは引かない(「影堂の掟」「影堂の頭」のような、
    名前を含むだけのアイデアが材料に積み上がる)。
    どちらも無い語だけ、名前・呼び名に語が入っていれば `IDEA_NAME_SCORE` を、意味の近さが近い順に `IDEA_VECTOR_TOP` 件までのうち
    `IDEA_VECTOR_FLOOR` 以上ならその近さを足す。
    名前にも意味にも当たらず、本文(基本の本文と呼び名の受け止め方)にだけ語が入っていれば `_TEXT_SCORE` を足す
    (主題が別でも語に触れるアイデアを、「〇〇について」の探し方で拾う。意味の近さは主題が違うと届かない)。
    `IDEA_PARTIAL_MIN_LETTERS` より短い語は、名前・呼び名の完全一致だけで引く。
    `location_id` / `time` / `custom_stamp_id` を渡すと、その場所・時刻・暦のアイデア(と呼び名の行)に絞る。
    作品の文脈(`story_scope`)が立っていれば、その作品の木に絞る(近い順の上位に、ほかの世界のアイデアを混ぜない)。
    `names_only` なら本文の部分一致を使わない(本文にだけ語の出るアイデアは、語の指す事柄と別物のことが多い)。
    意味の近さは `names_only` でも本文と比べる(言い換えの名前より、本文の方が語の指す事柄に近く出る)。
    `with_maybe` なら、何にも当たらなかった語について、下限に届かない近い順の上位を `maybe` に入れて返す(`keywords` の空いた行になる)。
    言い換えが下限のすぐ下に出ることがあり、「無い」と決める前に読めるようにする。
    """
    location_ids = common_query.idea_scope_ids(s, location_id) if location_id is not None else None
    story_id = story_scope.current_story_id()
    story_ids = None if story_id is None else common_query.world_story_ids(s, story_id)
    narrowed = dictionary_query.idea_narrowed(story_ids, custom_stamp_id)
    vectors = vectors_by_keyword(keywords, query_vectors)
    proper = proper_names(s, [draft.keyword for draft in keywords])
    parts = list(EmbeddingPart)
    found: dict[int, IdeaHit] = {}
    for idea_draft in unique_ideas(keywords):
        spelled = spellings(idea_draft.keyword)
        vector = vectors.get(idea_draft.keyword)
        with_text = not names_only and _partial(spelled)
        named = {idea.id: idea for idea in s.scalars(dictionary_query.ideas_by_keywords_select(
            spelled, location_ids, time, with_text=with_text, narrowed=narrowed)).all()}
        exact = {idea_id: idea for idea_id, idea in named.items() if _exact_hit(idea, spelled)}
        if exact or idea_draft.keyword in proper:
            for idea_id, idea in exact.items():
                hit = found.setdefault(idea_id, IdeaHit(idea=idea, score=0.0, keywords=[]))
                hit.score = max(hit.score, constants.IDEA_NAME_SCORE)
                hit.keywords.append(idea_draft.keyword)
                hit.bound.append(idea_draft.keyword)
            continue
        nearest: dict[int, float] = {}
        if vector is not None and query_vectors is not None:
            nearest = {idea_id: similarity for idea_id, similarity in s.execute(dictionary_query.ideas_by_vector_select(
                vector, query_vectors.model, parts, location_ids, time, narrowed).limit(constants.IDEA_VECTOR_TOP)).all()}
        near = {idea_id: similarity for idea_id, similarity in nearest.items() if similarity >= constants.IDEA_VECTOR_FLOOR}
        matched = False
        for idea_id in dict.fromkeys([*named, *near]):
            idea = named.get(idea_id) or s.get_one(Idea, idea_id)
            name_hit = _name_hit(idea, spelled)
            similarity = near.get(idea_id)
            score = (constants.IDEA_NAME_SCORE if name_hit else 0.0) + (similarity or 0.0)
            if similarity is None and not name_hit and with_text and _text_hit(idea, spelled):
                score = _TEXT_SCORE
            if not score:
                continue
            matched = True
            hit = found.setdefault(idea_id, IdeaHit(idea=idea, score=0.0, keywords=[]))
            # 語ごとの点を足さず、一番いい語の点にする。近さで切らないので、候補の少ない所では同じアイデアがどの語でも
            # 上位に入り、足すと弱い当たりが積み上がって、一つの語にはっきり当たったアイデアより上に来る
            hit.score = max(hit.score, score)
            hit.keywords.append(idea_draft.keyword)
            if name_hit:
                hit.bound.append(idea_draft.keyword)
            if similarity is not None:
                hit.similarities[idea_draft.keyword] = similarity
        if with_maybe and not matched and _partial(spelled):
            for idea_id, similarity in nearest.items():
                hit = found.setdefault(idea_id, IdeaHit(idea=s.get_one(Idea, idea_id), score=0.0, keywords=[]))
                hit.score = max(hit.score, similarity)
                hit.maybe[idea_draft.keyword] = similarity
    ranked = sorted(found.values(), key=lambda hit: (-hit.score, hit.idea.id))
    return ranked[:limit]
