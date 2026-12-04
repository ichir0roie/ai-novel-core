"use client";

import { createContext, useContext } from "react";

/** 行の画面が db から読み直す間隔 */
export const AUTO_REFRESH_MS = 10_000;

/** 行の画面のオートの読み直しの様子。画面で書きかけの欄があれば止まる(`paused`)。全画面の欄(FullscreenText)が見出しに出す */
export type AutoRefreshState = {
  paused: boolean;
  /** 最後に読んだ時刻(表示用の文字列) */
  at: string | null;
  error: string | null;
};

export const AutoRefreshContext = createContext<AutoRefreshState | null>(null);

export const useAutoRefresh = () => useContext(AutoRefreshContext);
