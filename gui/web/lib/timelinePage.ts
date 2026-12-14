"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

/** 時間の軸を持つ画面(overview など)で共通に使うフック */

/** dirty のあいだ、タブを閉じる・再読み込みする前に確かめる(ページの中の移動では出ないので、そちらは画面ごとに確かめる) */
export function useWarnBeforeUnload(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
}

/**
 * スクロールする欄(`.timeline-scroll`)の大きさ。height は軸(`.timeline-axis`)を除いた見える高さ。
 * viewport は縮尺を決める幅で、横の枠を開いても変わらないよう、欄と枠を並べた外枠(`frame` に合う祖先。無ければ欄)の幅を取る。
 * 枠を開くたびに縮尺が変わると、札がみな組み直されて動いてしまう。
 * 欄の大きさが変わるたびに測り直す。scrollBoxRef を欄の ref に渡す
 */
export function useScrollBox(frame?: string) {
  const [box, setBox] = useState({ viewport: 0, height: 0 });
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const scrollBoxRef = useCallback((element: HTMLDivElement | null) => {
    scrollRef.current = element;
    if (!element) return;
    const outer = (frame && element.closest<HTMLElement>(frame)) || element;
    const measure = () => {
      const axis = element.querySelector<HTMLElement>(".timeline-axis")?.offsetHeight ?? 0;
      // 縦のスクロールバーの幅は、外枠の幅からも引く
      const bar = element.offsetWidth - element.clientWidth;
      setBox({ viewport: Math.max(0, outer.clientWidth - bar), height: Math.max(0, element.clientHeight - axis) });
    };
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    if (outer !== element) observer.observe(outer);
    return () => observer.disconnect();
  }, [frame]);
  return { box, setBox, scrollRef, scrollBoxRef };
}

/** 今の URL の引数を書き換えて path へ移る(履歴は積まない)。値が null・空なら引数を外す */
export function useReplaceQuery(path: string) {
  const router = useRouter();
  const search = useSearchParams();
  return useCallback(
    (changes: Record<string, string | number | null>) => {
      const params = new URLSearchParams(search.toString());
      for (const [key, value] of Object.entries(changes)) {
        if (value === null || value === "") params.delete(key);
        else params.set(key, String(value));
      }
      router.replace(`${path}?${params}`);
    },
    [router, search, path],
  );
}

/** 画面の座標 (x, y) の下にある、selector に合う札。札の data-id が skip にあるものは飛ばす */
export function cardUnder(x: number, y: number, selector: string, skip?: Set<number>): HTMLElement | null {
  return (
    document
      .elementsFromPoint(x, y)
      .map((el) => el.closest<HTMLElement>(selector))
      .find((el) => el && !skip?.has(Number(el.dataset.id))) ?? null
  );
}
