"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useSaveShortcut } from "@/lib/saving";
import { T } from "@/lib/text";

type Props = {
  title: string;
  value: string;
  onChange: (value: string) => void;
  /** 変更は画面に残したまま閉じる */
  onBack: () => void;
  /** 閉じて保存する。保存の口が無い欄(足すモーダルなど)では渡さず、✓ は閉じるだけになる */
  onSave?: () => void;
  /** db から読み直す。書きかけのせいでこの欄に新しい中身を入れなかったら true。渡さなければ読み直しの口を出さない */
  onRefresh?: () => Promise<boolean>;
};

const AUTO_REFRESH_MS = 10_000;
const AUTO_REFRESH_KEY = "fullscreen-text-auto-refresh";

function readAutoRefresh(): boolean {
  try {
    return window.localStorage.getItem(AUTO_REFRESH_KEY) === "1";
  } catch {
    return false;
  }
}

function writeAutoRefresh(on: boolean) {
  try {
    window.localStorage.setItem(AUTO_REFRESH_KEY, on ? "1" : "0");
  } catch {
    // 覚えられなくても、開いている間の切り替えは効く
  }
}

type RefreshStatus = { at: string; held: boolean } | { error: string } | null;

/** 本文の欄を画面全体に広げて読み書きする。左上に欄の名前、右上に読み直し・戻る・保存のアイコン。Escape で戻る。
 * 狭い画面では、入力中(キーボードが開いている間)はその一行を隠して全部を文に使う(隠すのは CSS)。
 * 広い画面では見出しの一行は隠さない(キーボードが無く、隠すと戻る口が見えなくなる)。
 * 読み直しは、Claude が db の本文を直していくのを、ここで指示を出しながら見るためのもの。オートにすると一定の間隔で読み直す。
 * 画面で書きかけの欄は読み直しても上書きしない(onRefresh 側で残す)。 */
export default function FullscreenText({ title, value, onChange, onBack, onSave, onRefresh }: Props) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const [typing, setTyping] = useState(false);
  // キーボードが開くと見えている高さ(visualViewport)だけが縮み、fixed の 100dvh のままでは下がキーボードに隠れる
  const [view, setView] = useState<{ top: number; height: number } | null>(null);
  const [auto, setAuto] = useState(() => onRefresh !== undefined && readAutoRefresh());
  const [refreshing, setRefreshing] = useState(false);
  const [status, setStatus] = useState<RefreshStatus>(null);
  useSaveShortcut(() => onSave?.(), onSave !== undefined);
  const doneLabel = onSave ? T.record.saveAndClose : T.record.done;

  // 間隔で呼ぶ読み直しは、古い描画の onRefresh を掴まないよう ref から呼ぶ
  const refreshRef = useRef(onRefresh);
  useEffect(() => {
    refreshRef.current = onRefresh;
  });
  const inFlight = useRef(false);
  const refresh = async () => {
    const run = refreshRef.current;
    if (!run || inFlight.current) return;
    inFlight.current = true;
    setRefreshing(true);
    try {
      const held = await run();
      setStatus({ at: new Date().toLocaleTimeString(), held });
    } catch (e) {
      setStatus({ error: e instanceof Error ? e.message : String(e) });
    } finally {
      inFlight.current = false;
      setRefreshing(false);
    }
  };
  const refreshLatest = useRef(refresh);
  useEffect(() => {
    refreshLatest.current = refresh;
  });

  useEffect(() => {
    if (!auto) return;
    void refreshLatest.current();
    const timer = window.setInterval(() => void refreshLatest.current(), AUTO_REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [auto]);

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

  const statusText =
    status === null
      ? null
      : "error" in status
        ? T.record.refreshFailed(status.error)
        : status.held
          ? T.record.refreshHeld(status.at)
          : T.record.refreshedAt(status.at);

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
        {onRefresh && (
          <>
            {statusText && (
              <span className={`fullscreen-text-status ${status && ("error" in status || status.held) ? "warn" : ""}`}>{statusText}</span>
            )}
            <button
              type="button"
              className={`ghost fullscreen-text-auto ${auto ? "on" : ""}`}
              aria-pressed={auto}
              title={T.record.autoRefreshHint}
              onClick={() => {
                writeAutoRefresh(!auto);
                setAuto(!auto);
              }}
            >
              {T.record.autoRefresh}
            </button>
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
          </>
        )}
        <button type="button" className="ghost icon" onClick={onBack} aria-label={T.record.back} title={T.record.back}>
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M10 6l-6 6 6 6M4 12h16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
        <button type="button" className="ghost icon" onClick={onSave ?? onBack} aria-label={doneLabel} title={doneLabel}>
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
