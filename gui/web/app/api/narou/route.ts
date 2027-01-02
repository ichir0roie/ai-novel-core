import type { NextRequest } from "next/server";
import { authorize } from "@/lib/apiServer";
import { ncodeOf } from "@/lib/ncode";
import { T } from "@/lib/text";

// 小説家になろうの今の反応(ブックマーク・評価・感想の数など)を、なろう小説 API から読んでそのまま返す口。
// API(Lambda)は VPC の中で外へ出られないので、画面の SSR から読む。なろうの決まりでキャッシュは長くても 2 週間なので、どこにも残さない
export const dynamic = "force-dynamic";

const NAROU_API = "https://api.syosetu.com/novelapi/api/";
// 題・N コード・最終投稿・投稿した話数・文字数・総合/日/週/月のポイント・ブックマーク・感想・レビュー・評価の点と人数
const FIELDS = "t-n-gl-ga-l-gp-dp-wp-mp-f-imp-r-a-ah";
const TIMEOUT = 10_000;

export async function GET(request: NextRequest): Promise<Response> {
  if (!(await authorize(request))) return Response.json({ detail: T.signInRequired }, { status: 401 });
  const novel = Number(request.nextUrl.searchParams.get("novel"));
  if (!Number.isSafeInteger(novel) || novel <= 0) return Response.json({ detail: "novel(なろうの小説の番号)が要る" }, { status: 400 });
  try {
    const response = await fetch(`${NAROU_API}?out=json&of=${FIELDS}&ncode=${ncodeOf(novel)}`, {
      cache: "no-store", signal: AbortSignal.timeout(TIMEOUT),
    });
    if (!response.ok) throw new Error(`Narou API: ${response.status}`);
    // 先頭は件数だけの行。無い小説・検索から外した小説は、その行しか返らない
    const [, found] = (await response.json()) as [unknown, unknown?];
    if (!found) return Response.json({ detail: T.narou.notFound(ncodeOf(novel)) }, { status: 404 });
    return Response.json(found);
  } catch (e) {
    return Response.json({ detail: e instanceof Error ? e.message : String(e) }, { status: 502 });
  }
}
