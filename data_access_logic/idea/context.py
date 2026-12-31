"""下書き(一段目)と清書(二段目)のあいだに挟む中間段。

下書きから語を洗い出してアイデアと照らし、当たったアイデアとその上位を清書に渡す(下位は付けない)。
当たらなかった語は足さない(AI の推した説明が、設定として次の清書に渡らないように)。足すのは、語を選んだ側が `add_ideas` を呼んだときだけ。
"""

import logging
import math

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic import constants
from data_access_logic.idea.alias import called
from data_access_logic.idea.classification import find_or_create_classification
from data_access_logic.idea.models import (
    AddedIdeas, IdeaContextSerialized, IdeaHit, IdeaMaterial, IdeaDraft, MaybeIdea, NearIdea, QueryVectors,
    RelatedIdeaMaterial, unique_ideas,
)
from data_access_logic.idea.search import proper_names, search, spellings, vectors_by_keyword
from data_access_logic.query import common_query
from db.schema import Idea, IdeaHistory
from db.stamp import Stamp

logger = logging.getLogger(__name__)


def _dated(ideas: list[IdeaMaterial], time: Stamp | None) -> list[IdeaMaterial]:
    # その時刻にもうあるのかが分からないアイデアを渡すと、後の時代の設定が前の時代に紛れ込む
    if time is None:
        return ideas
    return [idea for idea in ideas if idea.started_at(time)]


def _added(s: Session, idea_draft: IdeaDraft, location_id: int | None, time: Stamp | None) -> Idea | None:
    # 場所・時刻の外にあって検索に当たらなかった同じ名前のアイデアは、二重に足さずそれを結ぶ
    existing = s.scalar(select(Idea).where(Idea.name.in_(spellings(idea_draft.keyword))).order_by(Idea.id))
    if existing is not None:
        return existing

    if proper_names(s, [idea_draft.keyword]):
        return None

    classification = find_or_create_classification(s, idea_draft.kind, location_id)
    # 足すアイデアは、話の場所の属する世界線で効く。作中の人物が知るものかは分からないので、知る相手の無い行で場所と期間だけを持つ。
    # 期間は語の時期、言えなければ語の出た文の時刻から(始まりを空けると、時期未定として次から引けなくなる)
    world = common_query.location_path(s, location_id)[0] if location_id is not None else None
    idea = Idea(
        name=idea_draft.keyword,
        kind=idea_draft.kind if classification is None else classification.kind,
        text=idea_draft.description,
        parent_idea_id=classification.id if classification is not None else None,
        histories=[IdeaHistory(location_id=None if world is None else world.id, name=idea_draft.keyword,
                               start=idea_draft.start or time, end=idea_draft.end)],
    )
    s.add(idea)
    s.flush()
    logger.info(f"アイデアを足した: {idea.name}(id={idea.id})")
    return idea


def _related(s: Session, hits: list[IdeaMaterial], time: Stamp | None) -> list[IdeaMaterial]:
    """当たったアイデアと、その上位。下位は付けない(「魔物」のような分類に当たると、下位の種類がまるごと付いて膨らむ)。"""
    related = {idea.id: idea for idea in hits}
    for idea in hits:
        parent_id = idea.parent_idea_id
        while parent_id is not None and parent_id not in related:
            parent = s.get(Idea, parent_id)
            if parent is None:
                break
            related[parent.id] = IdeaMaterial.model_validate(parent)
            parent_id = parent.parent_idea_id
    return _dated(list(related.values()), time)[:constants.IDEA_CONTEXT_LIMIT]  # 足した上位にも掛ける


def _cosine(left: list[float], right: list[float]) -> float:
    norm = math.sqrt(sum(value * value for value in left)) * math.sqrt(sum(value * value for value in right))
    return sum(a * b for a, b in zip(left, right, strict=True)) / norm if norm else 0.0


def _near_of(keyword: str, hits: list[IdeaHit], added: list[tuple[Idea, list[float]]],
             vector: list[float] | None) -> list[NearIdea]:
    """`keyword` に意味で当たった既存のアイデアと、同じ呼び出しで先に足したアイデア(問いのベクトルどうしで比べる)を、近い順に。"""
    near = [NearIdea(keyword=keyword, idea_id=hit.idea.id, name=hit.idea.name, similarity=hit.similarities[keyword])
            for hit in hits if keyword in hit.similarities]
    if vector is not None:
        near += [NearIdea(keyword=keyword, idea_id=idea.id, name=idea.name,
                          similarity=_cosine(vector, idea_vector)) for idea, idea_vector in added]
    return sorted(near, key=lambda idea: -idea.similarity)


def _near_line(near: list[NearIdea]) -> str:
    return "、".join(f"{idea.name}(id={idea.idea_id}) {idea.similarity:.3f}" for idea in near) or "無し"


def resolve_ideas(
    s: Session, keywords: list[IdeaDraft], location_id: int | None, time: Stamp | None, names_only: bool = False,
    query_vectors: QueryVectors | None = None,
) -> IdeaContextSerialized:
    """洗い出した語をアイデアと照らし、当たったアイデアとその上位を返す。当たらなかった語は足さない(足すのは `add_ideas`)。
    `names_only` なら、本文の部分一致では当てない(`search`)。
    `query_vectors` は語と同じ順の問いのベクトル。渡せば、意味の近いアイデアにも当てる。
    """
    found = search(s, keywords, location_id, time, names_only=names_only, query_vectors=query_vectors, with_maybe=True)
    hits = [hit for hit in found if hit.keywords]
    maybe = [MaybeIdea(keyword=keyword, idea_id=hit.idea.id, name=hit.idea.name, similarity=round(similarity, 3),
                       text=(hit.idea.text or "")[:constants.IDEA_CONTEXT_LETTERS])
             for hit in found if _dated([hit.idea], time) for keyword, similarity in hit.maybe.items()]
    dated_hits = _dated([hit.idea for hit in hits[:constants.IDEA_CONTEXT_LIMIT]], time)
    related = _related(s, dated_hits, time)
    histories = called(s, [idea.id for idea in related], location_id, time)
    return IdeaContextSerialized(
        hits=dated_hits,
        related=[RelatedIdeaMaterial(idea=idea, history=histories.get(idea.id)) for idea in related],
        maybe=sorted(maybe, key=lambda idea: -idea.similarity),
    )


def add_ideas(
    s: Session, drafts: list[IdeaDraft], location_id: int | None, time: Stamp | None,
    query_vectors: QueryVectors | None = None,
) -> AddedIdeas:
    """呼ぶ側が選んだ語を、既にあるアイデアに結べなければ新しいアイデアとして足す。
    結ぶのは、語が名前・呼び名に入っているときだけ。意味が近いだけのアイデアは `near` に並べ、語は足す
    (作者が `MergeIdea` で畳むかを決める)。

    足すアイデアの効く期間は、履歴の行の語の `start` / `end`(時期のはっきりしない語は `time` から)。
    """
    hits = search(s, drafts, location_id, time, query_vectors=query_vectors)
    vectors = vectors_by_keyword(drafts, query_vectors)

    bound = {keyword for hit in hits for keyword in hit.bound}
    added: dict[int, Idea] = {}
    added_vectors: list[tuple[Idea, list[float]]] = []
    near: list[NearIdea] = []
    for idea_draft in unique_ideas(drafts):
        if idea_draft.keyword in bound:
            continue
        vector = vectors.get(idea_draft.keyword)
        idea = _added(s, idea_draft, location_id, time)
        if idea is None:
            continue
        added.setdefault(idea.id, idea)
        close = [other for other in _near_of(idea_draft.keyword, hits, added_vectors, vector) if other.idea_id != idea.id]
        near += close
        if close:
            logger.info(f"足した {idea.name}(id={idea.id}) の近いアイデア: {_near_line(close)}")
        if vector is not None:
            added_vectors.append((idea, vector))
    return AddedIdeas(added=list(added.values()), bound=[hit.idea for hit in hits if hit.bound], near=near)
