import type { NextConfig } from "next";
import { PHASE_PRODUCTION_BUILD } from "next/constants";
import { loginRequired } from "./lib/auth";
import { lambdaUrlRegion } from "./lib/lambdaUrl";

// `/api/*` は `app/api/[...path]/route.ts` が API(FastAPI、`NOVEL_API_URL`)へ流す
const nextConfig: NextConfig = {
  // next dev はビルド先ごとに 1 つしか動かせないので、テストで起こすときは別のビルド先(`.next-test`)を渡す
  distDir: process.env.NOVEL_WEB_DIST_DIR ?? ".next",
  // dev 起動のたびに AGENTS.md / CLAUDE.md を生やさない
  agentRules: false,
  experimental: { agentUpgrade: false },
};

// 公開の API(Lambda の関数 URL)に向けたビルドでログインの値が抜けると、誰でも読み書きできる画面が出るので、建てずに止める
export default function config(phase: string): NextConfig {
  if (phase === PHASE_PRODUCTION_BUILD && process.env.NOVEL_API_URL && lambdaUrlRegion(process.env.NOVEL_API_URL) && !loginRequired) {
    throw new Error("NEXT_PUBLIC_NOVEL_USER_POOL_ID と NEXT_PUBLIC_NOVEL_USER_POOL_CLIENT_ID が無い。ログインの無い画面を公開しないよう、ビルドを止める");
  }
  return nextConfig;
}
