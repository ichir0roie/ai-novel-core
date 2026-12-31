"use client";

import { useState, type ReactNode } from "react";
import FullscreenText from "./FullscreenText";
import { withoutRuby } from "@/lib/ruby";
import { T } from "@/lib/text";

type Props = {
  /** 画面全体に広げたときの左上の見出し */
  title: string;
  /** 画面全体に広げたとき、見出しの前に添える、どの行の文か(FullscreenText の label) */
  label?: string;
  value: string;
  onChange: (value: string) => void;
  /** 広げた画面の ✓ で閉じて保存し、Ctrl+S で広げたまま保存する。渡さなければ ✓ は閉じるだけ */
  onSave?: () => void;
  /** 広げた画面の ↻ で、この欄を db から読み直す */
  onRefresh?: () => Promise<void>;
  /** 広げた画面で読む形(本文のルビ付きの文など)。渡せば、書く形との切り替えを出す */
  preview?: ReactNode;
  /** 広い画面でその場に出す欄 */
  children: ReactNode;
};

/** 大きなテキスト欄。広い画面では children をその場に出し、狭い画面(globals.css の max-width: 960px)では
 * 数行の抜粋のボタンにして、押すと画面全体に広げて直す(FullscreenText)。
 * 広い画面でも、欄の右上のボタンから画面全体に広げて文だけに集中できる。
 * どちらを出すかは幅で CSS が決める(JS で幅を読むと、読み違えたときに広い画面の欄のまま出る) */
export default function OpenableText({ title, label, value, onChange, onSave, onRefresh, preview, children }: Props) {
  const [open, setOpen] = useState(false);
  // 読む形のある欄(話の本文)だけがルビを持つ。抜粋と字数には入れない
  const excerpt = preview ? withoutRuby(value) : value;
  return (
    <>
      <div className="section-inline">{children}</div>
      <button
        type="button"
        className="ghost section-full"
        onClick={() => setOpen(true)}
        aria-label={T.record.fullscreen}
        title={T.record.fullscreen}
      >
        <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
          <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      <button type="button" className="section-open" onClick={() => setOpen(true)}>
        <span className={`section-open-text ${value === "" ? "empty" : ""}`}>{value === "" ? T.record.emptyText : excerpt}</span>
        <span className="section-open-foot">
          <span>{T.record.letters(excerpt.length)}</span>
          <span>{T.record.openFull}</span>
        </span>
      </button>
      {open && (
        <FullscreenText
          title={title}
          label={label}
          value={value}
          onChange={onChange}
          onBack={() => setOpen(false)}
          onRefresh={onRefresh}
          onSave={onSave}
          preview={preview}
        />
      )}
    </>
  );
}
