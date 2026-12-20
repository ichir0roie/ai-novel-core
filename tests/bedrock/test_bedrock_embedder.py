"""本物の Amazon Bedrock を呼ぶ埋め込みのテスト。費用と権限が要るので、`DEM_BEDROCK_TESTS=1` のときだけ回す:

    DEM_BEDROCK_TESTS=1 .venv/bin/python -m pytest tests/bedrock -q -p no:warnings
"""
import math
import os

import pytest

from ai.bedrock.embedder import BedrockEmbedder
from db.schema import EMBEDDING_DIMENSIONS

pytestmark = pytest.mark.skipif(os.environ.get("DEM_BEDROCK_TESTS") != "1", reason="DEM_BEDROCK_TESTS=1 のときだけ")


def _cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def test_query_is_closer_to_its_meaning_than_to_an_unrelated_text():
    embedder = BedrockEmbedder()
    query = embedder.embed(["病: 血の病。親から子へ伝わる"], "query")[0]
    near, far = embedder.embed(["遺伝子異常: 親から子へ受け継がれる体の異常", "市場: 港で魚を売り買いする所"], "document")

    assert len(query) == EMBEDDING_DIMENSIONS
    assert _cosine(query, near) > _cosine(query, far) + 0.1
    assert embedder.input_tokens > 0


def test_batches_over_the_limit():
    embedder = BedrockEmbedder()
    vectors = embedder.embed([f"語{i}" for i in range(100)], "document")
    assert len(vectors) == 100
