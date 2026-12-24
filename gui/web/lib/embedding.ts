// 意味の近さで探すための埋め込みを、SSR から Amazon Bedrock で作る。API の Lambda は NAT の無い VPC にいて Bedrock に届かないので、
// ここで作って段・入口に渡す(python の手元の実装は ai/bedrock/embedder.py。モデル・次元・向きの決め方をそろえる)
import { Sha256 } from "@aws-crypto/sha256-js";
import { defaultProvider } from "@aws-sdk/credential-provider-node";
import { SignatureV4 } from "@smithy/signature-v4";

// infra/lib/config.ts の embedding.modelId と同じ(IAM の権限はこのモデルにだけ付ける)
export const EMBEDDING_MODEL = process.env.NOVEL_EMBED_MODEL ?? "cohere.embed-v4:0";
// ローカル版(.docs/local.md)は Bedrock を使わない。gui/dev.py が "none" を渡す
export const EMBEDDING_ENABLED = EMBEDDING_MODEL !== "none";
// db/schema.py の EMBEDDING_DIMENSIONS
const DIMENSIONS = 1024;
// Cohere の埋め込みが一回で受ける文の数
const BATCH = 96;
const MAX_LETTERS = 8000;
const region = process.env.NOVEL_EMBED_REGION ?? process.env.AWS_REGION ?? "ap-northeast-1";
const signer = new SignatureV4({ service: "bedrock", region, credentials: defaultProvider(), sha256: Sha256 });

export type EmbedKind = "query" | "document";

async function embedBatch(texts: string[], kind: EmbedKind): Promise<number[][]> {
  const hostname = `bedrock-runtime.${region}.amazonaws.com`;
  const path = `/model/${encodeURIComponent(EMBEDDING_MODEL)}/invoke`;
  const body = JSON.stringify({
    texts: texts.map((text) => text.slice(0, MAX_LETTERS) || " "),
    input_type: kind === "query" ? "search_query" : "search_document",
    output_dimension: DIMENSIONS,
    embedding_types: ["float"],
  });
  const signed = await signer.sign({
    method: "POST", protocol: "https:", hostname, path,
    headers: { host: hostname, "content-type": "application/json", accept: "application/json" },
    body,
  });
  // 署名は符号化した path で計算されるので、送る URL も同じ形にする
  const response = await fetch(`https://${hostname}${path}`, {
    method: "POST",
    headers: Object.fromEntries(Object.entries(signed.headers).filter(([name]) => name.toLowerCase() !== "host")),
    body,
    cache: "no-store",
  });
  if (!response.ok) throw new Error(`Bedrock の埋め込み(${EMBEDDING_MODEL})が ${response.status} を返した: ${(await response.text()).slice(-1000)}`);
  const vectors = ((await response.json()) as { embeddings: { float: number[][] } }).embeddings.float;
  if (vectors.length !== texts.length) throw new Error(`埋め込みの数が合わない(渡した ${texts.length} 件、返った ${vectors.length} 件)`);
  return vectors;
}

export async function embed(texts: string[], kind: EmbedKind): Promise<number[][]> {
  const vectors: number[][] = [];
  for (let start = 0; start < texts.length; start += BATCH) {
    vectors.push(...(await embedBatch(texts.slice(start, start + BATCH), kind)));
  }
  return vectors;
}
