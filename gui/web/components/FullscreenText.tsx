"use client";

import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useSaveShortcut } from "@/lib/saving";
import { T } from "@/lib/text";
import { fitHeight } from "./FieldInput";
import { RefreshIcon } from "./RefreshButton";

type Props = {
  title: string;
  /** 見出しの前に添える、どの行の文か(話の本文なら話のタイトルと番号)。渡さなければ欄の名前だけを出す */
  label?: string;
  value: string;
  onChange: (value: string) => void;
  /** 変更は画面に残したまま閉じる */
  onBack: () => void;
  /** 保存する。✓ は保存して閉じ、Ctrl+S は広げたまま保存する(書きながら何度も保存できるように)。
   * 保存の口が無い欄(足すモーダルなど)では渡さず、✓ は閉じるだけになる */
  onSave?: () => void;
  /** ↻ で、この欄を db から読み直す(書きかけを捨ててよいかは呼ぶ側が尋ねる)。渡さなければ ↻ を出さない */
  onRefresh?: () => Promise<void>;
  /** 読む形(本文のルビ付きの文など)。渡せば、書く形との切り替えを出す */
  preview?: ReactNode;
};

/** 本文の欄を画面全体に広げて読み書きする。左上にどの行の文か(label)と欄の名前、右上に読み直し・戻る・保存のアイコン。Escape で戻る。
 * 狭い画面では、入力中(キーボードが開いている間)はその一行を隠して全部を文に使う(隠すのは CSS)。
 * 広い画面では見出しの一行は隠さない(キーボードが無く、隠すと戻る口が見えなくなる)。
 * ↻ や画面の更新ボタンで読み直して替わった中身は、そのまま映す。
 * 文の欄は中でスクロールせず中身の行数ぶん伸び、読む位置は画面全体のスクロールで動かす(見出しの一行は上に貼り付ける)。 */
export default function FullscreenText({ title, label, value, onChange, onBack, onSave, onRefresh, preview }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const [typing, setTyping] = useState(false);
  const [reading, setReading] = useState(false);
  // キーボードが開くと見えている高さ(visualViewport)だけが縮み、fixed の 100dvh のままでは下がキーボードに隠れる
  const [view, setView] = useState<{ top: number; height: number } | null>(null);
  useSaveShortcut(() => onSave?.(), onSave !== undefined);
  const doneLabel = onSave ? T.record.saveAndClose : T.record.done;
  const [refreshing, setRefreshing] = useState(false);
  const refresh = async () => {
    if (!onRefresh) return;
    setRefreshing(true);
    try {
      await onRefresh();
    } finally {
      setRefreshing(false);
    }
  };

  // 欄の高さを中身に合わせる。一度 auto に戻すと画面が縮んでスクロールが上へ飛ぶので、測る間の位置を戻す。
  // 読み直しで中身が替わると、カーソルが末尾へ飛んでそこまでスクロールするので、読んでいた位置とカーソルも
  // 覚えておき、画面で打った以外の変化のあとに戻す
  const typed = useRef(value);
  const scrollTop = useRef(0);
  const selection = useRef<[number, number]>([0, 0]);
  useLayoutEffect(() => {
    const area = ref.current;
    const box = pane.current;
    if (!area || !box) return;
    const top = box.scrollTop;
    area.style.height = "auto";
    area.style.height = `${fitHeight(area)}px`;
    box.scrollTop = top;
    if (value === typed.current) return;
    typed.current = value;
    box.scrollTop = scrollTop.current;
    if (document.activeElement === area) {
      const [start, end] = selection.current;
      area.setSelectionRange(Math.min(start, value.length), Math.min(end, value.length));
      box.scrollTop = scrollTop.current;
    }
  }, [value, reading]);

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
      ref={pane}
      className={`fullscreen-text ${typing ? "typing" : ""}`}
      style={view ? { top: view.top, height: view.height } : undefined}
      onKeyDown={(e) => {
        if (e.key !== "Escape") return;
        // 下にあるモーダル(Modal は window で Escape を受ける)まで閉じないよう、ここで止める
        e.stopPropagation();
        onBack();
      }}
      onScroll={(e) => {
        scrollTop.current = e.currentTarget.scrollTop;
      }}
    >
      <div className="fullscreen-text-head">
        <h2>
          {label && <span className="fullscreen-text-label">{label}</span>}
          {title}
        </h2>
        {preview && (
          <button type="button" className="ghost" aria-pressed={reading} title={reading ? T.ruby.writeHint : T.ruby.readHint} onClick={() => setReading(!reading)}>
            {reading ? T.ruby.write : T.ruby.read}
          </button>
        )}
        {onRefresh && (
          <button
            type="button"
            className={`ghost icon ${refreshing ? "spinning" : ""}`}
            onClick={() => void refresh()}
            disabled={refreshing}
            aria-label={T.record.refresh}
            title={T.record.refresh}
          >
            <RefreshIcon />
          </button>
        )}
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
      {preview && reading ? (
        <div className="fullscreen-text-read">{preview}</div>
      ) : (
        <textarea
          ref={ref}
          value={value}
          placeholder={T.record.emptyText}
          onChange={(e) => {
            typed.current = e.target.value;
            onChange(e.target.value);
          }}
          onSelect={(e) => {
            selection.current = [e.currentTarget.selectionStart, e.currentTarget.selectionEnd];
          }}
          onFocus={() => setTyping(true)}
          onBlur={() => setTyping(false)}
        />
      )}
    </div>,
    document.body,
  );
}
