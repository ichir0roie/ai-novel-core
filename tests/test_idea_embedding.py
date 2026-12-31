"""アイデアの埋め込み(`data_access_logic/embedding/`・`flows/embedding.py`)と、意味の近さを使うアイデアの検索・照らし。
埋め込みは偽物(`tool.test.mock_embedder`。字の二字組が重なる文ほど近い)。"""
import math
import uuid

import pytest
from sqlalchemy import select

from data_access_logic import constants, embedder
from data_access_logic.embedding import steps as embedding_steps
from data_access_logic.embedding.documents import EmbeddedTable, history_document, idea_documents
from data_access_logic.flows.embedding import query_text, refresh_embeddings
from data_access_logic.idea.context import add_ideas
from data_access_logic.idea.models import AddedIdeas, IdeaDraft, QueryVectors
from data_access_logic.idea.search_ideas import FoundIdea, _still_maybe
from data_access_logic.step import run
from db.schema import Embedding, EmbeddingPart, Idea, Story, get_env_session
from db.stamp import Stamp
from gui.api import interface


def _stale(model: str) -> list:
    return run(embedding_steps.stale_documents, embedding_steps.StaleForm(model=model))


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def _call(entrance_id: str, args: dict):
    return interface.call(interface.entrance_class(entrance_id), args)


def test_refresh_embeds_only_stale_documents(world, mock_embedder):
    refresh_embeddings(mock_embedder, EmbeddedTable.IDEA)
    assert _stale(mock_embedder.model) == []

    with get_env_session() as s, s.begin():
        idea = s.get_one(Idea, world.idea_id)
        idea.text = "テスト用の技術を改めたもの"
        idea.histories[0].detail = "都で広まった呼び名"
        history_id = idea.histories[0].id
    stale = _stale(mock_embedder.model)
    assert {(document.idea_id, document.idea_history_id, document.part) for document in stale} == {
        (world.idea_id, None, EmbeddingPart.TEXT), (None, history_id, EmbeddingPart.CALLED)}
    assert refresh_embeddings(mock_embedder, EmbeddedTable.IDEA) == 2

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
    # 前の回の同じ名前のアイデアが近い順の上位を埋めるので、件数の上限をゆるめる
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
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
    # 意味の近さで当たらなくても、本文に語が入るアイデアは低い点で拾う(主題が別でも語に触れる行)
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 0)
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "用の技術", "kind": "技術"}], "location_id": world.location_id, "time": "1200/04/01"})

    found = {idea["id"]: idea for idea in result}
    assert world.idea_id in found
    assert (found[world.idea_id]["score"], found[world.idea_id]["similarity"]) == (0.5, None)


@pytest.mark.parametrize("floor", [0.0, 1.0])
def test_search_drops_ideas_below_the_floor(world, monkeypatch, floor):
    # 名前にも本文にも語の入らないアイデアは、近い順の上位でも、近さが下限に届かなければ当たらない
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
    monkeypatch.setattr(constants, "IDEA_VECTOR_FLOOR", floor)
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "まるで関わりの無い技術"}], "location_id": world.location_id})

    assert (world.idea_id in {idea["id"] for idea in result if idea["keywords"]}) == (floor == 0.0)


def test_search_shows_ideas_below_the_floor_as_maybe(world, monkeypatch):
    # 何にも当たらなかった語だけ、下限に届かない近いアイデアを候補として返す。当たりとは `keywords` が空なことで分かる
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
    monkeypatch.setattr(constants, "IDEA_VECTOR_FLOOR", 1.1)
    lost, named = "まるで関わりの無い語", "テスト魔導"
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": lost}, {"keyword": named}], "location_id": world.location_id})

    found = {idea["id"]: idea for idea in result}
    assert (found[world.idea_id]["keywords"], set(found[world.idea_id]["maybe"])) == ([named], {lost})
    assert all(named not in idea["maybe"] for idea in result)
    only_maybe = [idea for idea in result if not idea["keywords"]]
    assert only_maybe and all(set(idea["maybe"]) == {lost} for idea in only_maybe)


def test_resolve_keeps_maybe_out_of_the_material(world, monkeypatch):
    # 候補は `maybe` にだけ並べ、当たり(`hits`・`ideas`)にも、AI に渡す材料にも入れない
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
    monkeypatch.setattr(constants, "IDEA_VECTOR_FLOOR", 1.1)
    lost = "まるで関わりの無い語"
    result = _call("idea.resolve_ideas.ResolveIdeas", {
        "ideas": [{"keyword": lost}], "location_id": world.location_id, "time": "1200/04/01"})

    assert (result["ideas"], result["hits"]) == ([], [])
    [maybe] = [idea for idea in result["maybe"] if idea["idea_id"] == world.idea_id]
    assert (maybe["keyword"], bool(maybe["text"])) == (lost, True)


def test_search_over_calendars_drops_maybe_of_matched_words():
    # 時刻だけを渡すと暦ごとに探す。一つの暦で当たった語に、ほかの暦の候補を付けない
    def idea(id: int, keywords: list[str], maybe: dict[str, float]) -> FoundIdea:
        return FoundIdea(id=id, name=str(id), kind="概念", called=str(id), score=0.0, keywords=keywords, maybe=maybe)

    found = _still_maybe([idea(1, ["灯り"], {}), idea(2, [], {"灯り": 0.4}),
                          *(idea(10 + n, [], {"霧": 0.40 - n / 100}) for n in range(constants.IDEA_VECTOR_TOP + 2))])

    assert [one.id for one in found] == [1, *(10 + n for n in range(constants.IDEA_VECTOR_TOP))]


def test_search_without_time_matches_called_rows_of_any_period(world):
    # 時刻を渡さなければ、始まりの入った呼び名の行(「テスト術」は 1150 から)にも名前で当たる
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "テスト術", "kind": "技術"}], "location_id": world.location_id})

    assert world.idea_id in {idea["id"] for idea in result}


def test_search_reads_time_in_the_calendar_of_each_idea():
    # 場所を渡さず作品が決まらなくても、時刻はアイデアの暦で読む(西暦で読むと、長日暦の 0150 年は西暦 150 年になって外れる)
    calendar = _call("custom_stamp.commit_custom_stamp.CommitCustomStamp", {"custom_stamp": {
        "name": "テスト長日暦", "offset": "5000/01/01", "hours_per_day": 27, "days_per_week": 7, "months": [{"days": 31}] * 12}})
    with get_env_session() as s:
        story = Story(name="テスト長日の物語", text="", custom_stamp_id=calendar["id"])
        s.add(story)
        s.commit()
        story_id = story.id
    idea = _call("idea.commit_idea.CommitIdea", {"idea": {
        "name": "テスト長日灯", "kind": "技術", "text": "長日暦の世界の灯り", "story_id": story_id,
        "histories": [{"location_id": None, "start": "0100/01/01", "end": None, "name": "テスト長日灯"}]}})

    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "テスト長日灯", "kind": "技術"}], "time": "0150/01/01"})

    assert idea["id"] in {found["id"] for found in result}


def _nearest(mock_embedder, draft: IdeaDraft, idea_id: int) -> float:
    """偽物の埋め込みで、語の問いのベクトルとアイデアの文との一番の近さ。"""
    with get_env_session() as s:
        idea = s.get_one(Idea, idea_id)
        documents = [*idea_documents(idea.id, idea.name, idea.kind, idea.text),
                     *(history_document(history.id, history.name, history.detail) for history in idea.histories)]
    query = mock_embedder.embed([query_text(draft)], "query")[0]
    return max(_cosine(query, mock_embedder.embed([document.text], "document")[0]) for document in documents)


def _add(mock_embedder, drafts: list[IdeaDraft], location_id: int) -> AddedIdeas:
    refresh_embeddings(mock_embedder, EmbeddedTable.IDEA)
    vectors = QueryVectors(model=mock_embedder.model,
                           vectors=mock_embedder.embed([query_text(draft) for draft in drafts], "query"))
    with get_env_session() as s, s.begin():
        return add_ideas(s, drafts, location_id, Stamp.parse("1200/04/01"), query_vectors=vectors)


def test_add_ideas_adds_the_word_even_when_an_idea_is_near(world, mock_embedder, monkeypatch):
    # どれだけ近くても、名前が違えば結ばずに足し、近いアイデアは `near` に返す(「北門」と「南門」のような別物を弾かない)
    draft = IdeaDraft(keyword=f"テスト魔導灯{uuid.uuid4().hex[:6]}", description="都の技術", kind="技術", start="1100")
    similarity = _nearest(mock_embedder, draft, world.idea_id)
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
    monkeypatch.setattr(constants, "IDEA_VECTOR_FLOOR", 0.0)

    result = _add(mock_embedder, [draft], world.location_id)

    assert [idea.name for idea in result.added] == [draft.keyword]
    near = {idea.idea_id: idea.similarity for idea in result.near}
    assert near[world.idea_id] == pytest.approx(similarity)


def test_near_tells_each_keywords_own_similarity(world, mock_embedder, monkeypatch):
    # 同じアイデアに二つの語が当たっても、`near` の近さはその語自身の近さ(ほかの語の高い近さを写さない)
    suffix = uuid.uuid4().hex[:6]
    drafts = [IdeaDraft(keyword=f"テスト魔導の灯{suffix}", description="都の技術", kind="技術"),
              IdeaDraft(keyword=f"遠い語{suffix}", description="関わりの薄い技術", kind="概念")]
    expected = {draft.keyword: _nearest(mock_embedder, draft, world.idea_id) for draft in drafts}
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
    monkeypatch.setattr(constants, "IDEA_VECTOR_FLOOR", 0.0)

    result = _add(mock_embedder, drafts, world.location_id)

    near = {idea.keyword: idea.similarity for idea in result.near if idea.idea_id == world.idea_id}
    assert near == pytest.approx(expected)


def test_near_lists_ideas_added_by_the_same_call(world, mock_embedder):
    # 一度の呼び出しで似た語を二つ渡しても両方足し、後の語の `near` に先に足したアイデアを並べる
    suffix = uuid.uuid4().hex[:6]
    first = IdeaDraft(keyword=f"霧笛の灯台{suffix}", description="港の霧笛の灯台", kind="施設")
    second = IdeaDraft(keyword=f"霧笛の灯台守{suffix}", description="港の霧笛の灯台", kind="施設")

    result = _add(mock_embedder, [first, second], world.location_id)

    ids = {idea.name: idea.id for idea in result.added}
    assert set(ids) == {first.keyword, second.keyword}
    assert (second.keyword, ids[first.keyword]) in {(idea.keyword, idea.idea_id) for idea in result.near}


def test_search_keeps_short_keywords_to_whole_names(world, monkeypatch):
    # 一字の語は、名前・本文に含むだけのアイデアには当てない(「翼」で翼の付く行がまるごと当たらないように)
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 0)
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "導", "kind": "技術"}], "location_id": world.location_id})

    assert world.idea_id not in {idea["id"] for idea in result}


def test_search_does_not_compare_proper_names_by_meaning(world, mock_embedder, monkeypatch):
    # 場所の名前は、意味の近さで引かない(名前の字面に寄った場違いな当たりになる)
    monkeypatch.setattr(constants, "IDEA_VECTOR_TOP", 1000)
    result = _call("idea.search_ideas.SearchIdeas", {
        "keywords": [{"keyword": "テスト都", "kind": "施設"}], "location_id": world.location_id})

    assert all(idea["similarity"] is None for idea in result)
