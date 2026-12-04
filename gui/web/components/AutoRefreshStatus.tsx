"use client";

import { useState } from "react";
import { useAutoRefresh } from "@/lib/autoRefresh";
import { T } from "@/lib/text";

type Props = {
  /** ↻ で書きかけを捨てて db から読み直す(捨てる範囲は呼ぶ側が決める) */
  onRefresh: () => Promise<void>;
  /** 手で直してオートを止めているときの知らせ(↻ で何を捨てるかを添える) */
  pausedText: string;
};

/** 行の画面のオートの読み直しの様子(最後に読んだ時刻・止めた知らせ・失敗)と ↻。行の画面のボタン列と、全画面の欄の見出しで使う */
export default function AutoRefreshStatus({ onRefresh, pausedText }: Props) {
  const auto = useAutoRefresh();
  const [refreshing, setRefreshing] = useState(false);
  if (!auto) return null;

  const text = auto.error ? T.record.refreshFailed(auto.error) : auto.paused ? pausedText : auto.at && T.record.refreshedAt(auto.at);
  const refresh = async () => {
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };
  return (
    <span className="auto-refresh">
      {text && <span className={`auto-refresh-status ${auto.error || auto.paused ? "warn" : ""}`}>{text}</span>}
      <button
        type="button"
        className={`ghost icon ${refreshing ? "spinning" : ""}`}
        onClick={() => void refresh()}
        disabled={refreshing}
        aria-label={T.record.refresh}
        title={T.record.refresh}
      >
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
          <path d="M20 12a8 8 0 1 1-2.34-5.66M20 4v4.5h-4.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
    </span>
  );
}
