import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_access_logic.query import common_query
from db.schema import Idea, IdeaHistory

logger = logging.getLogger(__name__)


def _anchor(s: Session, location_id: int | None) -> tuple[Idea, int] | None:
    """場所の道筋を末端から遡り、その場所自身を表すアイデア(通常は「星」)が見つかった一番深いものと、その場所の id。
    アイデアの場所は履歴の行で持つ。"""
    if location_id is None:
        return None
    for step in reversed(common_query.location_path(s, location_id)):
        idea = s.scalar(
            select(Idea).join(IdeaHistory, IdeaHistory.idea_id == Idea.id)
            .where(Idea.kind == step.kind, IdeaHistory.location_id == step.id).order_by(Idea.id))
        if idea is not None:
            return idea, step.id
    return None


def classification_kinds(s: Session, location_id: int | None) -> list[str] | None:
    """`location_id` の属する世界・星を表すアイデアの下にある分類の種別。場所を表すアイデアが見つからなければ None。"""
    found = _anchor(s, location_id)
    if found is None:
        return None
    anchor, _ = found
    return list(s.scalars(select(Idea.name).where(Idea.parent_idea_id == anchor.id, Idea.kind == Idea.name)
                          .order_by(Idea.id)).all())


def find_or_create_classification(s: Session, kind: str, location_id: int | None) -> Idea | None:
    """`kind` をまとめる分類のアイデアを、`location_id` の属する世界・星を表すアイデアの下から探し、無ければその下に作る。
    `name == kind` の分類が無ければ、名前が `kind` に含まれる分類(「組織の種類」なら「組織」)のうち一番長い名前のものを使う。
    場所を表すアイデアが見つからなければ、親を決めようがないので None(呼び出し側は `parent_idea_id` を付けない)。"""
    found = _anchor(s, location_id)
    if found is None:
        return None
    anchor, anchor_location_id = found
    classifications = s.scalars(select(Idea).where(Idea.parent_idea_id == anchor.id, Idea.kind == Idea.name)
                                .order_by(Idea.id)).all()
    existing = next((row for row in classifications if row.name == kind), None) or max(
        (row for row in classifications if row.name in kind), key=lambda row: len(row.name), default=None)
    if existing is not None:
        return existing
    # 分類は作中の人物が知るものではないので、知る相手の無い行で効く場所だけを持つ
    classification = Idea(
        name=kind, kind=kind, parent_idea_id=anchor.id, text=f'{anchor.name}における「{kind}」のアイデアをまとめる分類。',
        histories=[IdeaHistory(location_id=anchor_location_id, name=kind)])
    s.add(classification)
    s.flush()
    logger.info(f"分類を足した: {classification.name}(id={classification.id})")
    return classification
