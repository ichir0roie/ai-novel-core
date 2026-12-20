#!/usr/bin/env python3
"""Amazon Bedrock の埋め込み(手元の `data_access_logic.embedder.current` の既定)。資格情報は AWS CLI のプロファイルから取る。"""
from __future__ import annotations

import json
import logging
import os
from functools import cached_property

from data_access_logic.embedder import EmbedKind, EmbeddingUnavailable
from db.schema import EMBEDDING_DIMENSIONS

logger = logging.getLogger(__name__)

# infra/lib/config.ts の embedding.modelId と同じものにする(IAM の権限はこのモデルにだけ付ける)
MODEL = "cohere.embed-v4:0"
# Cohere の埋め込みが一回の呼び出しで受ける文の数の上限
BATCH = 96
# 一つの文の字数の上限。アイデアの本文はこれより短いが、念のため切る(Cohere v4 は 12 万トークンまで受ける)
_MAX_LETTERS = 8000

_INPUT_TYPES = {"query": "search_query", "document": "search_document"}


class BedrockEmbedder:
    def __init__(self, model: str | None = None, region: str | None = None):
        self.model = model or os.environ.get("DEM_EMBED_MODEL", MODEL)
        self.region = region or os.environ.get("DEM_EMBED_REGION") or os.environ.get("AWS_REGION") or "ap-northeast-1"
        # 呼び出しごとの入力トークンの合計(費用の見積もりに使う)
        self.input_tokens = 0

    @cached_property
    def _client(self):
        # boto3 の import は重いので、埋め込みを使うときまで遅らせる
        import boto3

        return boto3.client("bedrock-runtime", region_name=self.region)

    def embed(self, texts: list[str], kind: EmbedKind) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), BATCH):
            vectors += self._embed_batch(texts[start:start + BATCH], kind)
        return vectors

    def _embed_batch(self, texts: list[str], kind: EmbedKind) -> list[list[float]]:
        body = {"texts": [text[:_MAX_LETTERS] or " " for text in texts], "input_type": _INPUT_TYPES[kind],
                "output_dimension": EMBEDDING_DIMENSIONS, "embedding_types": ["float"]}
        from botocore.exceptions import BotoCoreError, ClientError

        try:
            response = self._client.invoke_model(modelId=self.model, body=json.dumps(body, ensure_ascii=False),
                                                 contentType="application/json", accept="application/json")
        except (BotoCoreError, ClientError) as error:
            raise EmbeddingUnavailable(f"Bedrock の埋め込み({self.model})を呼べない: {error}") from error
        headers = response["ResponseMetadata"]["HTTPHeaders"]
        self.input_tokens += int(headers.get("x-amzn-bedrock-input-token-count", 0))
        vectors = json.loads(response["body"].read())["embeddings"]["float"]
        if len(vectors) != len(texts):
            raise RuntimeError(f"埋め込みの数が合わない(渡した {len(texts)} 件、返った {len(vectors)} 件)")
        return vectors
