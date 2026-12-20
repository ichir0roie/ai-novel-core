import type { NextRequest } from "next/server";
import { authorize } from "@/lib/apiServer";
import { EMBEDDING_MODEL, embed, type EmbedKind } from "@/lib/embedding";
import { T } from "@/lib/text";

// 文をベクトルにする口。web のセッション(web_session/embedder.py)が、探す語の問いのベクトルと、古い文の作り直しに使う
export const dynamic = "force-dynamic";

// 一回の要求で受ける文の数(画面の SSR の待ち時間と、応答の大きさを抑える)
const MAX_TEXTS = 960;

export async function POST(request: NextRequest): Promise<Response> {
  if (!(await authorize(request))) return Response.json({ detail: T.signInRequired }, { status: 401 });
  const { texts, kind } = (await request.json()) as { texts?: unknown; kind?: unknown };
  if (!Array.isArray(texts) || !texts.every((text) => typeof text === "string") || (kind !== "query" && kind !== "document")) {
    return Response.json({ detail: "texts(文字列の配列)と kind(query か document)が要る" }, { status: 400 });
  }
  if (texts.length > MAX_TEXTS) return Response.json({ detail: `texts は ${MAX_TEXTS} 件まで` }, { status: 400 });
  try {
    return Response.json({ model: EMBEDDING_MODEL, vectors: await embed(texts, kind as EmbedKind) });
  } catch (e) {
    return Response.json({ detail: e instanceof Error ? e.message : String(e) }, { status: 502 });
  }
}
