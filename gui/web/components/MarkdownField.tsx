"use client";

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import { markdownPlugins } from "@/lib/markdown";
import { AutoGrowTextarea, scrollParent, type EditStart } from "./FieldInput";
import { T } from "@/lib/text";

type Props = {
  value: string | null;
  onChange: (value: string) => void;
  /** 枠いっぱい(既定)ではなく、中身の行数ぶんの高さにする(すぐ下に一覧を続けて出す欄向け)。 */
  autoHeight?: boolean;
  /** 初めは枠に収まる行数だけを出し、クリックで全文を開閉する。編集は編集ボタンからだけ入る。 */
  collapsible?: boolean;
};

function MarkdownPreview({ text }: { text: string }) {
  return <ReactMarkdown remarkPlugins={markdownPlugins}>{text}</ReactMarkdown>;
}

/** 押した所の文字が、マークダウンの元の文の何文字目か。押した所の前後の数文字を元の文から探す。
 * 見つからなければ null(装飾をまたぐ所・同じ文が何度も出る所では外れることがある)。 */
function sourceOffsetAt(x: number, y: number, source: string): number | null {
  let node: Node | null = null;
  let offset = 0;
  if ("caretPositionFromPoint" in document) {
    const position = document.caretPositionFromPoint(x, y);
    node = position?.offsetNode ?? null;
    offset = position?.offset ?? 0;
  } else if ("caretRangeFromPoint" in document) {
    const range = (document as Document).caretRangeFromPoint(x, y);
    node = range?.startContainer ?? null;
    offset = range?.startOffset ?? 0;
  }
  if (!node || node.nodeType !== Node.TEXT_NODE) return null;
  const shown = node.textContent ?? "";
  const before = shown.slice(Math.max(0, offset - 12), offset);
  const after = shown.slice(offset, offset + 12);
  for (const [probe, lead] of [[before + after, before.length], [after, 0], [before, before.length]] as const) {
    if (probe === "") continue;
    const index = source.indexOf(probe);
    if (index >= 0) return index + lead;
  }
  return null;
}

/** 編集に入る前の、外のスクロール位置。 */
function scrollTopOf(el: HTMLElement): number | null {
  return scrollParent(el)?.scrollTop ?? null;
}

/** 本文の欄。表示中はマークダウンのプレビュー、クリックすると編集(textarea)に切り替わり、
 * フォーカスが外れるとまたプレビューに戻る。編集に入っても画面はスクロールさせず、押した所の近くにカーソルを置く。 */
export default function MarkdownField({ value, onChange, autoHeight, collapsible }: Props) {
  const [editing, setEditing] = useState<EditStart | null>(null);
  const text = value ?? "";

  if (editing) {
    return autoHeight || collapsible ? (
      <AutoGrowTextarea className="section" start={editing} value={text} onChange={onChange} onBlur={() => setEditing(null)} />
    ) : (
      <textarea
        className="section"
        autoFocus
        value={text}
        onChange={(e) => onChange(e.target.value)}
        onBlur={() => setEditing(null)}
      />
    );
  }
  if (collapsible) {
    return <CollapsiblePreview text={text} onEdit={(el) => setEditing({ at: null, y: null, scrollTop: scrollTopOf(el) })} />;
  }
  return (
    <div
      className={`section markdown-preview ${autoHeight ? "auto" : ""}`}
      onClick={(e) => {
        // 文の中のリンクは開くだけにする
        if ((e.target as HTMLElement).closest("a")) return;
        setEditing({ at: sourceOffsetAt(e.clientX, e.clientY, text), y: e.clientY, scrollTop: scrollTopOf(e.currentTarget) });
      }}
    >
      {text === "" ? (
        <span className="hint">{T.record.emptySection}</span>
      ) : (
        <MarkdownPreview text={text} />
      )}
    </div>
  );
}

/** 畳んだプレビュー。はみ出すかは幅と中身で変わるので、描いたあとの高さで見る。 */
function CollapsiblePreview({ text, onEdit }: { text: string; onEdit: (el: HTMLElement) => void }) {
  const [open, setOpen] = useState(false);
  const [clipped, setClipped] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || open) return;
    const measure = () => setClipped(el.scrollHeight > el.clientHeight + 1);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, [text, open]);
  const empty = text === "";
  const toggle = !empty && (open || clipped);

  return (
    <div className="markdown-collapsible">
      <div
        ref={ref}
        className={`section markdown-preview auto ${open ? "open" : "closed"} ${clipped && !open ? "clipped" : ""} ${toggle ? "toggle" : ""}`}
        title={toggle ? (open ? T.record.collapse : T.record.expand) : undefined}
        onClick={(e) => {
          if (empty) onEdit(e.currentTarget);
          else if (toggle) setOpen(!open);
        }}
      >
        {empty ? <span className="hint">{T.record.emptySection}</span> : <MarkdownPreview text={text} />}
      </div>
      <button type="button" className="ghost markdown-edit" onClick={(e) => onEdit(e.currentTarget)}>
        {T.record.edit}
      </button>
    </div>
  );
}
