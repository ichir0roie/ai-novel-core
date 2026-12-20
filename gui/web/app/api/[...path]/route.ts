import type { NextRequest } from "next/server";
import {
  API_KEY_HEADER, EXPANSION_HEADERS, REQUEST_HEADERS, RESPONSE_HEADERS, apiKey, apiUrl, authorize, encodeQuery, sign,
} from "@/lib/apiServer";
import { T } from "@/lib/text";

// ブラウザは同じオリジンの `/api/*` を叩き、ここがサーバー側で API(FastAPI)へ流す。
// 公開の API(Lambda の関数 URL)に置くときの合言葉 `NOVEL_API_KEY` はここでだけ足し、ブラウザには渡さない

export const dynamic = "force-dynamic";

async function forward(request: NextRequest, context: { params: Promise<{ path: string[] }> }): Promise<Response> {
  const caller = await authorize(request);
  if (!caller) return Response.json({ detail: T.signInRequired }, { status: 401 });
  const { path } = await context.params;
  const target = new URL(`${apiUrl}/api/${path.map(encodeURIComponent).join("/")}`);
  target.search = encodeQuery(request.nextUrl.searchParams);
  const headers = new Headers();
  for (const name of caller === "web" ? [...REQUEST_HEADERS, ...EXPANSION_HEADERS] : REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  // web のセッションは自分の合言葉(web)を付けてくる。API が呼ぶ側を見分けられるよう、それはそのまま流す
  const callerKey = caller === "web" ? request.headers.get(API_KEY_HEADER) : apiKey;
  if (callerKey) headers.set(API_KEY_HEADER, callerKey);
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const body = hasBody ? new Uint8Array(await request.arrayBuffer()) : undefined;
  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers: await sign(target, request.method, headers, body),
      body,
      cache: "no-store",
      redirect: "manual",
    });
  } catch (e) {
    const detail = `API(${apiUrl})に届かない: ${e instanceof Error ? e.message : String(e)}`;
    return Response.json({ detail }, { status: 502 });
  }
  const responseHeaders = new Headers();
  for (const name of RESPONSE_HEADERS) {
    const value = upstream.headers.get(name);
    if (value) responseHeaders.set(name, value);
  }
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

export { forward as GET, forward as POST, forward as PATCH, forward as PUT, forward as DELETE };
