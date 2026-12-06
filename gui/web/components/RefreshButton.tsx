"use client";

import { useState } from "react";
import { invalidateAllOptions } from "@/components/ReferenceSelect";
import { refreshAll, useCanRefresh } from "@/lib/refresh";
import { T } from "@/lib/text";

// 読み直しがすぐ終わっても押したのが分かるよう、少なくともこの間は回して見せる
const MIN_SPIN_MS = 400;

/** 今の画面を db から読み直すボタン。メニューボタン(Nav)の隣に浮かべ、読み直しの口(`useRefresh`)の無い画面では出さない。
 * 選択欄の選択肢も読み直す(Claude が足した人物・場所を選べるように) */
export default function RefreshButton() {
  const canRefresh = useCanRefresh();
  const [running, setRunning] = useState(false);
  if (!canRefresh) return null;

  const run = async () => {
    setRunning(true);
    try {
      invalidateAllOptions();
      await Promise.all([refreshAll(), new Promise((resolve) => setTimeout(resolve, MIN_SPIN_MS))]);
    } finally {
      setRunning(false);
    }
  };
  return (
    <button
      type="button"
      className={`refresh-fab ${running ? "spinning" : ""}`}
      onClick={() => void run()}
      disabled={running}
      aria-label={T.refresh.button}
      title={T.refresh.button}
    >
      <RefreshIcon />
    </button>
  );
}

export function RefreshIcon() {
  return (
    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
      <path d="M20 12a8 8 0 1 1-2.34-5.66M20 4v4.5h-4.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
