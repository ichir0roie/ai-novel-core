"""アイデアの埋め込み(`data_access_logic/embedding/`・`flows/embedding.py`)と、意味の近さを使うアイデアの検索・照らし。
埋め込みは偽物(`tool.test.mock_embedder`。字の二字組が重なる文ほど近い)。"""
import math

import pytest
from sqlalchemy import select

from data_access_logic import constants, embedder
from data_access_logic.embedding import steps as embedding_steps
from data_access_logic.embedding.documents import history_document, idea_documents
from data_access_logic.flows.embedding import query_text, refresh_embeddings
from data_access_logic.idea.models import IdeaDraft
from data_access_logic.step import run
from db.schema import Embedding, EmbeddingPart, Idea, get_env_session
from gui.api import interface


def _stale(model: str) -> list:
    return run(embedding_steps.stale_documents, embedding_steps.StaleForm(model=model))


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def _call(entrance_id: str, args: dict):
    return interface.call(interface.entrance_class(entrance_id), args)


def test_refresh_embeds_only_stale_documents(world, mock_embedder):
    refresh_embeddings(mock_embedder)
    assert _stale(mock_embedder.model) == []

    with get_env_session() as s, s.begin():
        idea = s.get_one(Idea, world.idea_id)
        idea.text = "テスト用の技術を改めたもの"
        idea.histories[0].detail = "都で広まった呼び名"
        history_id = idea.histories[0].id
    stale = _stale(mock_embedder.model)
    assert {(document.idea_id, document.idea_history_id, document.part) for document in stale} == {
        (world.idea_id, None, EmbeddingPart.TEXT), (None, history_id, EmbeddingPart.CALLED)}
    assert refresh_embeddings(mock_embedder) == 2

    with get_env_session() as s:
        s.delete(s.get_one(Idea, world.child_idea_id))
        s.commit()
        assert s.scalars(select(Embedding).where(Embedding.idea_id == world.child_idea_id)).all() == []


def test_documents_keep_essence_out_of_called_rows():
    # 呼び名の文には本質の名前を入れない(人物の記憶を探る検索に、作中の人物が知らない名前を混ぜない)
    assert history_document(1, "灯り術", "町で使う").text == "灯り術: 町で使う"
    assert [document.text for document in idea_documents(1, "魔導", "技術", None)] == ["技術: 魔導", "魔導"]


def test_search_finds_ideas_by_meaning_through_the_caller(world, mock_embedder, monkeypatch):
    # 名前に語の入らないアイデアも、意味(偽物では字の重なり)が近ければ当たる。呼ぶ口が問いのベクトルを足す。
    # 前の回の同じ名前のアイデアが近い順の上位を埋めるので、件数の上限としきい値をゆるめる
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
    monkeypatch.setattr(constants, "IDEA_VECTOR_HIT", 0.1)
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "テスト魔導の灯", "description": "都の技術", "kind": "技術"}],
        "location_id": world.location_id, "time": "1200/04/01"})

    found = {idea["id"]: idea for idea in result}
    assert world.idea_id in found and found[world.idea_id]["similarity"] is not None
    assert ("query", 1) in mock_embedder.calls


def test_search_without_embedder_uses_names_and_text(world, monkeypatch):
    # API の Lambda のように埋め込みを作れない所では、名前と本文の部分一致だけで探す
    monkeypatch.setattr(embedder, "_default", lambda: None)
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "テスト魔導", "kind": "技術"}], "location_id": world.location_id, "time": "1200/04/01"})

    found = {idea["id"]: idea for idea in result}
    assert world.idea_id in found and found[world.idea_id]["similarity"] is None


def test_search_keeps_text_only_hits_with_vectors(world, monkeypatch):
    # 意味の近さに届かなくても、本文に語が入るアイデアは低い点で拾う(主題が別でも語に触れる行)
    monkeypatch.setattr(constants, "IDEA_VECTOR_HIT", 1.1)
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "用の技術", "kind": "技術"}], "location_id": world.location_id, "time": "1200/04/01"})

    found = {idea["id"]: idea for idea in result}
    assert world.idea_id in found
    assert (found[world.idea_id]["score"], found[world.idea_id]["similarity"]) == (0.5, None)


@pytest.mark.parametrize("bound", [True, False])
def test_resolve_binds_only_near_enough_ideas(world, mock_embedder, monkeypatch, bound):
    draft = IdeaDraft(keyword="テスト魔導灯", description="都の技術", kind="技術", start="1100")
    with get_env_session() as s:
        idea = s.get_one(Idea, world.idea_id)
        documents = [*idea_documents(idea.id, idea.name, idea.kind, idea.text),
                     *(history_document(history.id, history.name, history.detail) for history in idea.histories)]
    query = mock_embedder.embed([query_text(draft)], "query")[0]
    similarity = max(_cosine(query, mock_embedder.embed([document.text], "document")[0]) for document in documents)
    # 偽物の近さに合わせて、同じものとみなす下限を当たりのすぐ下か上に置く
    monkeypatch.setattr(constants, "IDEA_VECTOR_HIT", similarity - 0.2)
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
    monkeypatch.setattr(constants, "IDEA_VECTOR_SAME", similarity - 0.01 if bound else similarity + 0.01)

    result = _call("idea.resolve_ideas.ResolveIdeas", {
        "ideas": [draft.model_dump(mode="json")], "location_id": world.location_id, "time": "1200/04/01"})

    assert world.idea_id in result["hits"]
    if bound:
        assert result["candidates"] == [] and result["near"] == []
    else:
        assert [candidate["name"] for candidate in result["candidates"]] == ["テスト魔導灯"]
        assert world.idea_id in [near["idea_id"] for near in result["near"]]
