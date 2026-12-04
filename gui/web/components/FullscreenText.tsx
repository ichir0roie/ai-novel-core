"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useSaveShortcut } from "@/lib/saving";
import { T } from "@/lib/text";
import AutoRefreshStatus from "./AutoRefreshStatus";

type Props = {
  title: string;
  value: string;
  onChange: (value: string) => void;
  /** 変更は画面に残したまま閉じる */
  onBack: () => void;
  /** 保存する。✓ は保存して閉じ、Ctrl+S は広げたまま保存する(書きながら何度も保存できるように)。
   * 保存の口が無い欄(足すモーダルなど)では渡さず、✓ は閉じるだけになる */
  onSave?: () => void;
  /** ↻ で、この欄の書きかけを捨てて db から読み直す。渡さなければ ↻ とオートの読み直しの様子を出さない */
  onRefresh?: () => Promise<void>;
};

/** 本文の欄を画面全体に広げて読み書きする。左上に欄の名前、右上に読み直し・戻る・保存のアイコン。Escape で戻る。
 * 狭い画面では、入力中(キーボードが開いている間)はその一行を隠して全部を文に使う(隠すのは CSS)。
 * 広い画面では見出しの一行は隠さない(キーボードが無く、隠すと戻る口が見えなくなる)。
 * 行の画面のオートの読み直し(`lib/autoRefresh.ts`)で替わった中身をそのまま映し、その様子を見出しに出す。
 * 手で直すと行の画面が読み直しを止める。↻ はこの欄の書きかけを捨てて読み直し、オートに戻す。 */
export default function FullscreenText({ title, value, onChange, onBack, onSave, onRefresh }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const [typing, setTyping] = useState(false);
  // キーボードが開くと見えている高さ(visualViewport)だけが縮み、fixed の 100dvh のままでは下がキーボードに隠れる
  const [view, setView] = useState<{ top: number; height: number } | null>(null);
  useSaveShortcut(() => onSave?.(), onSave !== undefined);
  const doneLabel = onSave ? T.record.saveAndClose : T.record.done;

  // 読み直しで中身が替わると、textarea はカーソルを末尾へ飛ばしてそこまでスクロールする。
  // 読んでいた位置とカーソルを覚えておき、画面で打った以外の変化のあとに戻す
  const typed = useRef(value);
  const scrollTop = useRef(0);
  const selection = useRef<[number, number]>([0, 0]);
  useLayoutEffect(() => {
    const area = ref.current;
    if (!area || value === typed.current) return;
    typed.current = value;
    area.scrollTop = scrollTop.current;
    if (document.activeElement === area) {
      const [start, end] = selection.current;
      area.setSelectionRange(Math.min(start, value.length), Math.min(end, value.length));
      area.scrollTop = scrollTop.current;
    }
  }, [value]);

  useEffect(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;
    let last = viewport.height;
    const update = () => {
      // Android は戻るでキーボードを閉じてもフォーカスが残るので、見えている高さが戻ったら入力を終える
      if (viewport.height - last > 120 && document.activeElement === ref.current) ref.current?.blur();
      last = viewport.height;
      setView({ top: viewport.offsetTop, height: viewport.height });
    };
    update();
    viewport.addEventListener("resize", update);
    viewport.addEventListener("scroll", update);
    return () => {
      viewport.removeEventListener("resize", update);
      viewport.removeEventListener("scroll", update);
    };
  }, []);

  return createPortal(
    <div
      className={`fullscreen-text ${typing ? "typing" : ""}`}
      style={view ? { top: view.top, height: view.height } : undefined}
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        // 下にあるモーダル(Modal は window で Escape を受ける)まで閉じないよう、ここで止める
        e.stopPropagation();
        onBack();
      }}
    >
      <div className="fullscreen-text-head">
        <h2>{title}</h2>
        {onRefresh && <AutoRefreshStatus onRefresh={onRefresh} pausedText={T.record.refreshBlocked} />}
        <button type="button" className="ghost icon" onClick={onBack} aria-label={T.record.back} title={T.record.back}>
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M10 6l-6 6 6 6M4 12h16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
        <button type="button" className="ghost icon" onClick={() => {
            onSave?.();
            onBack();
          }}
          aria-label={doneLabel} title={doneLabel}>
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M5 12.5l4.5 4.5L19 7" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>
      <textarea
        ref={ref}
        value={value}
        placeholder={T.record.emptyText}
        onChange={(e) => {
          typed.current = e.target.value;
          onChange(e.target.value);
        }}
        onScroll={(e) => {
          scrollTop.current = e.currentTarget.scrollTop;
        }}
        onSelect={(e) => {
          selection.current = [e.currentTarget.selectionStart, e.currentTarget.selectionEnd];
        }}
        onFocus={() => setTyping(true)}
        onBlur={() => setTyping(false)}
      />
    </div>,
    document.body,
  );
}
