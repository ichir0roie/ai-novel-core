"use client";

import { useEffect, useState, type ReactNode } from "react";

type Shown = { text: string; left: number; top?: number; bottom?: number } | null;

const GAP = 6;
// `.tip` の max-width と余白
const TIP_WIDTH = 380;

/** 列・子の一覧の名前。かざすと仕様を出す(仕様があると分かるよう点線の下線を引く)。 */
export function Spec({ hint, children }: { hint: string; children: ReactNode }) {
  return (
    <span className="spec" data-hint={hint}>
      {children}
    </span>
  );
}

/** 押すと自分の動き(開く・並べる・入力する)がある所か。指で押したときは、その動きだけにして吹き出しを出さない */
function hasOwnAction(target: Element): boolean {
  return /pointer|text|grab/.test(getComputedStyle(target).cursor);
}

/** `data-hint` を持つ要素にかざすと、その文言を要素の下(画面の下の方なら上)に吹き出しで出す。layout に一つだけ置く。
 * 指ではかざせないので、押すと出し、ほかの所を押すかスクロールすると消す。ブラウザの `title` も指では読めないので、同じように出す。
 * 要素ごとに状態を持たせず一か所で拾うので、表・札・モーダルのどこに置いた名前でも同じに出る。 */
export default function HintLayer() {
  const [shown, setShown] = useState<Shown>(null);

  useEffect(() => {
    let current: Element | null = null;
    let touching = false;
    const clear = () => {
      current = null;
      setShown(null);
    };
    const show = (target: Element | null, text: string | null | undefined) => {
      if (target === current) return;
      current = target;
      if (!target || !text) {
        setShown(null);
        return;
      }
      const rect = target.getBoundingClientRect();
      const left = Math.max(GAP, Math.min(rect.left, window.innerWidth - TIP_WIDTH));
      setShown(rect.bottom > window.innerHeight * 0.7
        ? { text, left, bottom: window.innerHeight - rect.top + GAP }
        : { text, left, top: rect.bottom + GAP });
    };
    const over = (e: PointerEvent) => {
      if (e.pointerType === "touch") return;
      const target = e.target instanceof Element ? e.target.closest("[data-hint]") : null;
      show(target, target?.getAttribute("data-hint"));
    };
    const out = (e: PointerEvent) => {
      if (e.pointerType !== "touch" && !e.relatedTarget) clear();
    };
    const down = (e: PointerEvent) => {
      touching = e.pointerType === "touch";
      clear();
    };
    const tap = (e: MouseEvent) => {
      if (!touching) return;
      const target = e.target instanceof Element ? e.target.closest("[data-hint], [title]") : null;
      if (!target || hasOwnAction(target)) return;
      show(target, target.getAttribute("data-hint") ?? target.getAttribute("title"));
    };
    document.addEventListener("pointerover", over);
    document.addEventListener("pointerout", out);
    document.addEventListener("pointerdown", down);
    // 押した所が click を止めても拾えるよう、先に受ける
    document.addEventListener("click", tap, true);
    document.addEventListener("scroll", clear, true);
    return () => {
      document.removeEventListener("pointerover", over);
      document.removeEventListener("pointerout", out);
      document.removeEventListener("pointerdown", down);
      document.removeEventListener("click", tap, true);
      document.removeEventListener("scroll", clear, true);
    };
  }, []);

  if (!shown) return null;
  return (
    <div className="tip" style={{ left: shown.left, top: shown.top, bottom: shown.bottom }}>
      {shown.text}
    </div>
  );
}
