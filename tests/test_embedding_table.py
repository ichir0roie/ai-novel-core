"""埋め込みの表(`embedding`)と、ベクトルの型(`VectorType`)。"""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db.schema import EMBEDDING_DIMENSIONS, Embedding, EmbeddingPart, Idea, get_env_session


def _unit(axis: int) -> list[float]:
    vector = [0.0] * EMBEDDING_DIMENSIONS
    vector[axis] = 1.0
    return vector


def _row(idea: Idea, part: EmbeddingPart, vector: list[float], history_id: int | None = None) -> Embedding:
    return Embedding(idea_id=None if history_id else idea.id, idea_history_id=history_id, part=part,
                     model="test", source_hash="h", embedding=vector)


def test_vector_round_trip_and_distance(world):
    with get_env_session() as s:
        idea = s.get_one(Idea, world.idea_id)
        near = [0.0] * EMBEDDING_DIMENSIONS
        near[0], near[1] = 0.9, 0.1
        s.add_all([_row(idea, EmbeddingPart.NAME, _unit(0)), _row(idea, EmbeddingPart.TEXT, _unit(1))])
        s.commit()

        stored = s.scalars(select(Embedding).where(Embedding.idea_id == idea.id).order_by(Embedding.part)).all()
        assert [row.embedding[:2] for row in stored] == [[1.0, 0.0], [0.0, 1.0]]

        distance = Embedding.embedding.cosine_distance(near)
        ranked = s.execute(select(Embedding.part, distance).where(Embedding.idea_id == idea.id).order_by(distance)).all()
        assert [part for part, _ in ranked] == [EmbeddingPart.NAME, EmbeddingPart.TEXT]
        assert ranked[0][1] < ranked[1][1]


def test_history_row_and_cascade(world):
    with get_env_session() as s:
        idea = s.get_one(Idea, world.child_idea_id)
        history_id = idea.histories[0].id
        s.add_all([_row(idea, EmbeddingPart.NAME, _unit(0)), _row(idea, EmbeddingPart.CALLED, _unit(1), history_id)])
        s.commit()

        s.delete(idea)
        s.commit()
        left = s.scalars(select(Embedding).where(
            (Embedding.idea_id == world.child_idea_id) | (Embedding.idea_history_id == history_id))).all()
        assert left == []


@pytest.mark.parametrize("make", [
    # 呼び名なのに来歴の行が無い
    lambda idea: Embedding(idea_id=idea.id, part=EmbeddingPart.CALLED, model="test", source_hash="h", embedding=_unit(0)),
    # 出どころが二つ
    lambda idea: Embedding(idea_id=idea.id, idea_history_id=idea.histories[0].id, part=EmbeddingPart.CALLED,
                           model="test", source_hash="h", embedding=_unit(0)),
])
def test_constraints_reject(world, make):
    with get_env_session() as s:
        idea = s.get_one(Idea, world.idea_id)
        s.add(make(idea))
        with pytest.raises(IntegrityError):
            s.commit()


def test_unique_per_part_and_model(world):
    with get_env_session() as s:
        idea = s.get_one(Idea, world.idea_id)
        s.add_all([_row(idea, EmbeddingPart.NAME, _unit(0)), _row(idea, EmbeddingPart.NAME, _unit(1))])
        with pytest.raises(IntegrityError):
            s.commit()
