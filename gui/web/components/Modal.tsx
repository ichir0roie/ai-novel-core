"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

type Props = {
  title: string;
  onClose: () => void;
  children: ReactNode;
  actions?: ReactNode;
  // 画面の大部分を使う、幅の広いモーダル(データ表など)
  wide?: boolean;
  // 中身の幅に合わせて縮む、小さなモーダル(日時ピッカーなど)。wide と同時には使わない
  compact?: boolean;
};

// 開いているモーダルの重なり順。選択のモーダルは別のモーダルの中からも開くので、Escape は一番上のものだけを閉じる
const stack: symbol[] = [];

const FOCUSABLE = "a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), summary, [tabindex=\"0\"]";

/** 中央に浮かぶ汎用モーダル。背景クリックか Escape で閉じる。開いているあいだ Tab は中だけを回り、閉じたら開いた所へフォーカスを戻す。
 * 親の枠(表の行・別のモーダル)に切られないよう body の直下へ描く。 */
export default function Modal({ title, onClose, children, actions, wide, compact }: Props) {
  const close = useRef(onClose);
  const box = useRef<HTMLDivElement>(null);
  // 中の autoFocus が動かす前の、開いた所
  const [opener] = useState(() => document.activeElement);
  useEffect(() => {
    close.current = onClose;
  });

  useEffect(() => {
    const id = Symbol();
    stack.push(id);
    const modal = box.current;
    if (modal && !modal.contains(document.activeElement)) modal.focus();
    const onKey = (e: KeyboardEvent) => {
      if (stack[stack.length - 1] !== id) return;
      if (e.key === "Escape") close.current();
      if (e.key !== "Tab" || !modal) return;
      const items = [...modal.querySelectorAll<HTMLElement>(FOCUSABLE)].filter((item) => item.getClientRects().length > 0);
      const edge = e.shiftKey ? items[0] : items[items.length - 1];
      const inside = modal.contains(document.activeElement) && document.activeElement !== modal;
      if (!edge || (inside && document.activeElement !== edge)) return;
      e.preventDefault();
      (e.shiftKey ? items[items.length - 1] : items[0]).focus();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      stack.splice(stack.indexOf(id), 1);
      window.removeEventListener("keydown", onKey);
      // 閉じたあと、ほかの欄へ移っていれば動かさない
      const now = document.activeElement;
      if (opener instanceof HTMLElement && (now === null || now === document.body || modal?.contains(now))) opener.focus({ preventScroll: true });
    };
  }, [opener]);

  return createPortal(
    // portal の中のクリックも React の木では親へ伝わるので、背景・中身のどちらでも止める
    <div
      className="modal-backdrop"
      onClick={(e) => {
        e.stopPropagation();
        onClose();
      }}
    >
      <div
        ref={box}
        className={`modal ${wide ? "wide" : ""} ${compact ? "compact" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="modal-head">
          <h2>{title}</h2>
          <button type="button" className="ghost" onClick={onClose}>
            ×
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {actions && <div className="modal-actions">{actions}</div>}
      </div>
    </div>,
    document.body,
  );
}
