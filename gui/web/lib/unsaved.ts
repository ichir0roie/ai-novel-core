"use client";

import { useEffect, useRef } from "react";
import { T } from "@/lib/text";

// 今の画面に出ている書きかけの欄の名前。画面・右の枠・モーダルがそれぞれ付ける
const slots = new Set<{ current: string[] }>();

const unsavedKeys = () => [...slots].flatMap((slot) => slot.current);

/** 書きかけがあれば、捨てて画面を移ってよいかを尋ねる。移ってよければ true */
export function confirmLeave(): boolean {
  const keys = unsavedKeys();
  return keys.length === 0 || window.confirm(T.record.confirmLeave(keys));
}

/** 付けている間、keys(書きかけの欄の名前。無ければ空)が残るまま画面を移る・閉じる・読み直す前に確かめる。
 * リンク・`useOpenPage`・ブラウザの戻ると進むが尋ねる。`router.push` を直に呼ぶ所は尋ねないので、先に `confirmLeave` を呼ぶ */
export function useUnsaved(keys: string[]) {
  const slot = useRef<string[]>([]);
  useEffect(() => {
    slot.current = keys;
  });
  useEffect(() => {
    slots.add(slot);
    return () => void slots.delete(slot);
  }, []);
}

/** この画面のまま、別のページへ移るリンクか(別タブ・ダウンロード・同じページは除く) */
function leavingLink(e: MouseEvent): boolean {
  if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return false;
  const link = (e.target as Element | null)?.closest?.("a[href]") as HTMLAnchorElement | null;
  if (!link || link.hasAttribute("download") || (link.target && link.target !== "_self")) return false;
  const { origin, pathname, search } = window.location;
  // 別のサイトへ出るリンクは beforeunload が尋ねる
  return link.origin === origin && link.pathname + link.search !== pathname + search;
}

if (typeof window !== "undefined") {
  window.addEventListener("beforeunload", (e) => {
    if (unsavedKeys().length > 0) e.preventDefault();
  });
  // リンクはメニュー・関連の欄などあちこちにあるので、押されたところをまとめて受ける
  window.addEventListener(
    "click",
    (e) => {
      if (!leavingLink(e) || confirmLeave()) return;
      e.preventDefault();
      e.stopPropagation();
    },
    { capture: true },
  );
  // 戻る・進むを止められるのは Navigation API だけ。無いブラウザでは尋ねない
  (window as { navigation?: EventTarget }).navigation?.addEventListener("navigate", (e) => {
    if ((e as Event & { navigationType: string }).navigationType === "traverse" && e.cancelable && !confirmLeave()) e.preventDefault();
  });
}
