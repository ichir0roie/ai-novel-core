import type { NextRequest } from "next/server";
import { authorize, postApi } from "@/lib/apiServer";
import { EMBEDDING_MODEL, embed } from "@/lib/embedding";
import { isLocal } from "@/lib/mode";
import { T } from "@/lib/text";

// 古い・無い埋め込みを作り直す口。画面は行を保存したあとに叩く(python の流れは data_access_logic/flows/embedding.py)。
// 段は db だけで、古い文を返す段と、作ったベクトルを書く段を、この口が Bedrock を挟んでつなぐ
export const dynamic = "force-dynamic";

// 一回の書き込みの段に渡すベクトルの数(flows/embedding.py の STORE_BATCH)
const STORE_BATCH = 96;

type StaleDocument = {
  idea_id: number | null; idea_history_id: number | null; part: string; text: string; source_hash: string;
};

export async function POST(request: NextRequest): Promise<Response> {
  const caller = await authorize(request);
  if (!caller) return Response.json({ detail: T.signInRequired }, { status: 401 });
  // ローカル版は Bedrock を使わない
  if (isLocal) return Response.json({ model: EMBEDDING_MODEL, refreshed: 0 });
  try {
    const stale = (await postApi("/api/steps/embedding.steps.stale_documents", { model: EMBEDDING_MODEL }, request, caller)) as StaleDocument[];
    for (let start = 0; start < stale.length; start += STORE_BATCH) {
      const chunk = stale.slice(start, start + STORE_BATCH);
      const vectors = await embed(chunk.map((document) => document.text), "document");
      await postApi("/api/steps/embedding.steps.store_vectors", {
        model: EMBEDDING_MODEL,
        vectors: chunk.map((document, index) => ({
          idea_id: document.idea_id, idea_history_id: document.idea_history_id, part: document.part,
          source_hash: document.source_hash, embedding: vectors[index],
        })),
      }, request, caller);
    }
    return Response.json({ model: EMBEDDING_MODEL, refreshed: stale.length });
  } catch (e) {
    return Response.json({ detail: e instanceof Error ? e.message : String(e) }, { status: 502 });
  }
}
