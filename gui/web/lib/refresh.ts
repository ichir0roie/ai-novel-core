"use client";

import { useEffect, useRef, useSyncExternalStore } from "react";

/** db から読み直す口。Promise を返せば、更新ボタンは決着するまで回る */
export type Refresher = () => unknown;

type Slot = { current: Refresher | null };

// 今の画面に出ている読み直しの口。更新ボタン(components/RefreshButton)が押されたら全部を呼ぶ。
// 一覧と木のように、同じ画面の中で別々に読む部品がそれぞれ付ける
const slots = new Set<Slot>();
const listeners = new Set<() => void>();

const notify = () => listeners.forEach((listener) => listener());

const subscribe = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};

const hasRefresher = () => [...slots].some((slot) => slot.current !== null);

/** 付けている間、更新ボタンで refresh を呼ぶ。null の間は呼ばない(ほかに口が無ければボタンを出さない)。
 * 書きかけを捨てる読み直しなら、捨ててよいかを refresh の中で尋ねる */
export function useRefresh(refresh: Refresher | null) {
  // refresh は描画ごとに作り直されるので、付け外しはせず中身だけ差し替える
  const slot = useRef<Slot>({ current: null });
  useEffect(() => {
    const had = slot.current.current !== null;
    slot.current.current = refresh;
    if (had !== (refresh !== null)) notify();
  });
  useEffect(() => {
    const own = slot.current;
    slots.add(own);
    notify();
    return () => {
      slots.delete(own);
      notify();
    };
  }, []);
}

/** 今の画面に読み直しの口が一つでもあれば true */
export const useCanRefresh = () => useSyncExternalStore(subscribe, hasRefresher, () => false);

/** 今の画面の読み直しの口を全部呼ぶ。一つが失敗しても、ほかは読み直す(失敗はそれぞれの画面が出す) */
export async function refreshAll(): Promise<void> {
  await Promise.allSettled([...slots].map(async (slot) => slot.current?.()));
}
