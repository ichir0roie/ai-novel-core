#!/usr/bin/env python3
"""アイデアの検索。語が名前・呼び名に入っているか(部分一致)と、語と行の意味の近さ(埋め込み)を合わせて引く。

意味の近さは、探す語の問いのベクトル(`QueryVectors`。流れ・画面の SSR が作る)を渡されたときだけ比べる。渡されなければ、
名前と本文の部分一致だけで引く(API の Lambda は埋め込みを作れない)。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from data_access_logic import constants
from data_access_logic.ai_client import AIClient
from data_access_logic.idea.models import IdeaHit, IdeaDraft, IdeaDraftsByAI, QueryVectors, normalized, unique_ideas
from data_access_logic.query import common_query, dictionary_query
from db.schema import EmbeddingPart, Idea
from db.stamp import Stamp

# 埋め込みが無いときに、本文にだけ語が入っていたアイデアに付ける点
_TEXT_SCORE = 0.5

_SYSTEM = """\
渡す文から、世界の設定資料(用語集)と照らし合わせるべき語を抜き出す。
- 抜き出すのは、その世界に固有の、または世界の設定に関わる語(技術・道具・現象・病や体質・制度・身分・種族・組織の種類・信仰・歴史上の出来事・作中の呼び名など)。
- 人名と固有の場所の名前、設定上の意味を帯びていない日常の語は抜き出さない。
- 文が語として出さずに描いている設定上の事柄(症状の描写なら、その原因の体質や病)も、その事柄を指す語を keyword にしてよい。
- start は、文の時刻に初めて現れた事柄ならその時刻、「十年前から」ならそこから数えた年。"""


def keywords_of(text: str, ai: AIClient, time: Stamp | None = None) -> list[IdeaDraft]:
    """`text` から、アイデアと照らす語を AI に挙げさせる。答えなければ空。

    `time`(文の時刻)を渡すと、それと文の中身から語ごとの `start` / `end` を決めさせる。
    """
    if not (text or "").strip():
        return []
    when = f"この文の時刻: {time}\n\n" if time is not None else ""
    decided = ai.generate(
        f"{when}{text}\n\nこの文から、設定資料と照らし合わせる語を挙げる。",
        IdeaDraftsByAI, system=_SYSTEM, style_scope=None)
    if decided is None:
        return []
    return unique_ideas(list(decided.ideas))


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


def _name_hit(idea: Idea, spelled: list[str]) -> bool:
    # 場所・時代を問わず、作中の呼び名(idea_history)にも本質と同じ強さで当たる
    return any(_contains(name, spelling) for name in [idea.name, *(history.name for history in idea.histories)]
               for spelling in spelled)


def _text_hit(idea: Idea, spelled: list[str]) -> bool:
    return any(_contains(text, spelling) for text in [idea.text, *(history.detail or "" for history in idea.histories)]
               for spelling in spelled)


def _vectors_by_keyword(keywords: list[IdeaDraft], query_vectors: QueryVectors | None) -> dict[str, list[float]]:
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
) -> list[IdeaHit]:
    """語で引いたアイデアを、点の高い順に返す。

    語ごとに、名前・呼び名に語が入っていれば `IDEA_NAME_SCORE` を、意味の近さが近い順に `IDEA_VECTOR_TOP` 件までのうち
    `IDEA_VECTOR_HIT` 以上ならその近さを足す。
    名前にも意味にも当たらず、本文(基本の本文と呼び名の受け止め方)にだけ語が入っていれば `_TEXT_SCORE` を足す
    (主題が別でも語に触れるアイデアを、「〇〇について」の探し方で拾う。意味の近さは主題が違うと届かない)。
    `location_id` / `time` を渡すと、その場所・時刻で効くアイデア(と呼び名の行)に絞る。
    `names_only` なら本文の部分一致を使わない(本文にだけ語の出るアイデアは、語の指す事柄と別物のことが多い)。
    意味の近さは `names_only` でも本文と比べる(言い換えの名前より、本文の方が語の指す事柄に近く出る)。
    """
    location_ids = common_query.idea_scope_ids(s, location_id) if location_id is not None else None
    vectors = _vectors_by_keyword(keywords, query_vectors)
    parts = list(EmbeddingPart)
    found: dict[int, IdeaHit] = {}
    for idea_draft in unique_ideas(keywords):
        spelled = spellings(idea_draft.keyword)
        vector = vectors.get(idea_draft.keyword)
        with_text = not names_only
        named = {idea.id: idea for idea in s.scalars(dictionary_query.ideas_by_keywords_select(
            spelled, location_ids, time, with_text=with_text)).all()}
        near: dict[int, float] = {}
        if vector is not None and query_vectors is not None:
            near = {idea_id: similarity for idea_id, similarity in s.execute(dictionary_query.ideas_by_vector_select(
                vector, query_vectors.model, parts, location_ids, time).limit(constants.IDEA_VECTOR_TOP)).all()
                if similarity >= constants.IDEA_VECTOR_HIT}
        for idea_id in dict.fromkeys([*named, *near]):
            idea = named.get(idea_id) or s.get_one(Idea, idea_id)
            name_hit = _name_hit(idea, spelled)
            similarity = near.get(idea_id)
            score = (constants.IDEA_NAME_SCORE if name_hit else 0.0) + (similarity or 0.0)
            if similarity is None and not name_hit and with_text and _text_hit(idea, spelled):
                score = _TEXT_SCORE
            if not score:
                continue
            hit = found.setdefault(idea_id, IdeaHit(idea=idea, score=0.0, keywords=[]))
            hit.score += score
            hit.keywords.append(idea_draft.keyword)
            if name_hit or (similarity or 0.0) >= constants.IDEA_VECTOR_SAME:
                hit.bound.append(idea_draft.keyword)
            if similarity is not None:
                hit.similarity = max(hit.similarity or 0.0, similarity)
    ranked = sorted(found.values(), key=lambda hit: (-hit.score, hit.idea.id))
    return ranked[:limit]
