// 画面の SSR の `/api/*` の口(`app/api/`)が共に使う、呼ぶ側の確かめと、API(Lambda の関数 URL)への署名
import { createHash, timingSafeEqual } from "node:crypto";
import { Sha256 } from "@aws-crypto/sha256-js";
import { createServerRunner } from "@aws-amplify/adapter-nextjs";
import { defaultProvider } from "@aws-sdk/credential-provider-node";
import { SignatureV4 } from "@smithy/signature-v4";
import { fetchAuthSession } from "aws-amplify/auth/server";
import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import { amplifyConfig, loginRequired } from "@/lib/auth";
import { lambdaUrlRegion } from "@/lib/lambdaUrl";

export const apiUrl = (process.env.NOVEL_API_URL ?? "http://127.0.0.1:8765").replace(/\/+$/, "");
export const apiKey = process.env.NOVEL_API_KEY ?? "";
// web のセッションは Cognito に入らず、web 用の合言葉だけで `/api/*` を叩く。Lambda の `NOVEL_API_KEYS` の `web=` と同じ値
const webApiKey = process.env.NOVEL_WEB_API_KEY ?? "";
export const API_KEY_HEADER = "x-novel-api-key";

// クッキーのトークンは、adapter-nextjs が Cognito の公開鍵で署名を確かめてから読む
const { runWithAmplifyServerContext } = createServerRunner({ config: amplifyConfig });

// x-novel-story は画面が選んでいる作品(時刻をその作品の暦で出し入れする。`db/story_scope.py`)
export const REQUEST_HEADERS = ["content-type", "accept", "x-novel-story"];
// web のセッションの流れが運ぶ展開(`db/expansion_scope.py`)。画面からの書き込みには展開を立てないので、web のときだけ流す
export const EXPANSION_HEADERS = ["x-novel-expansion"];
export const RESPONSE_HEADERS = ["content-type", "cache-control", "location"];

// Lambda の関数 URL は認証が AWS_IAM なので、Amplify の SSR のコンピュートロールで SigV4 の署名を付ける。手元の API には付けない
const region = lambdaUrlRegion(apiUrl);
const signer = region
  ? new SignatureV4({ service: "lambda", region, credentials: defaultProvider(), sha256: Sha256, applyChecksum: true })
  : null;

// 長さや先頭の一致で比べる時間が変わらないよう、ハッシュを取って同じ長さにしてから比べる
function sameSecret(presented: string, expected: string): boolean {
  const digest = (value: string) => createHash("sha256").update(value).digest();
  return expected !== "" && timingSafeEqual(digest(presented), digest(expected));
}

async function signedIn(): Promise<boolean> {
  try {
    return await runWithAmplifyServerContext({
      nextServerContext: { cookies },
      operation: async (context) => (await fetchAuthSession(context)).tokens?.accessToken !== undefined,
    });
  } catch {
    return false;
  }
}

/** 要求を出したのが誰か。画面(Cognito に入ったブラウザ)なら "gui"、web のセッション(合言葉)なら "web"、どちらでもなければ null */
export async function authorize(request: NextRequest): Promise<"gui" | "web" | null> {
  const presentedKey = request.headers.get(API_KEY_HEADER);
  // ログインの設定が抜けたまま公開の API に署名して流すと、誰の要求でも通る。ビルドでも止める(`next.config.ts`)
  if (!loginRequired) return signer ? null : presentedKey ? "web" : "gui";
  if (presentedKey) return sameSecret(presentedKey, webApiKey) ? "web" : null;
  return (await signedIn()) ? "gui" : null;
}

// 署名は問い合わせを RFC 3986 で符号化し直した形で計算するので、送る方も同じ形に揃える(`+` と `%20` の食い違いで署名が外れる)
export function encodeQuery(params: URLSearchParams): string {
  const rfc3986 = (value: string) => encodeURIComponent(value).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);
  const pairs = [...params].map(([key, value]) => `${rfc3986(key)}=${rfc3986(value)}`);
  return pairs.length ? `?${pairs.join("&")}` : "";
}

export async function sign(target: URL, method: string, headers: Headers, body: Uint8Array | undefined): Promise<Headers> {
  if (!signer) return headers;
  const query: Record<string, string[]> = {};
  for (const [key, value] of target.searchParams) (query[key] ??= []).push(value);
  const signed = await signer.sign({
    method,
    protocol: target.protocol,
    hostname: target.hostname,
    path: target.pathname,
    query,
    headers: { ...Object.fromEntries(headers), host: target.hostname },
    body,
  });
  // host は fetch が URL から付ける
  return new Headers(Object.entries(signed.headers).filter(([name]) => name.toLowerCase() !== "host"));
}

/** SSR の中から API を呼ぶ(段 `/api/steps/<id>` など)。呼ぶ側の合言葉と、web のセッションが運ぶヘッダをそのまま流す */
export async function postApi(path: string, body: unknown, request: NextRequest, caller: "gui" | "web"): Promise<unknown> {
  const target = new URL(`${apiUrl}${path}`);
  const headers = new Headers({ "content-type": "application/json" });
  for (const name of caller === "web" ? [...REQUEST_HEADERS, ...EXPANSION_HEADERS] : REQUEST_HEADERS) {
    const value = request.headers.get(name);
    if (value && name !== "content-type") headers.set(name, value);
  }
  const callerKey = caller === "web" ? request.headers.get(API_KEY_HEADER) : apiKey;
  if (callerKey) headers.set(API_KEY_HEADER, callerKey);
  const encoded = new TextEncoder().encode(JSON.stringify(body));
  const response = await fetch(target, {
    method: "POST", headers: await sign(target, "POST", headers, encoded), body: encoded, cache: "no-store",
  });
  if (!response.ok) throw new Error(`${path} が ${response.status} を返した: ${(await response.text()).slice(-2000)}`);
  return response.json();
}
