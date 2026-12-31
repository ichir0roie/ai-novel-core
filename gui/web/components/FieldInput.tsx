"use client";

import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import type { ColumnMeta } from "@/lib/api";
import MarkdownField from "./MarkdownField";
import OpenableText from "./OpenableText";
import { ChoicePicker } from "./Picker";
import ReferenceSelect, { ReferenceMultiSelect } from "./ReferenceSelect";
import StampInput from "./StampInput";
import TreeReferenceSelect from "./TreeReferenceSelect";
import { T } from "@/lib/text";

// 親子を持つテーブル(場所・アイデア)は、一覧ではなくツリーで選ばせる
const TREE_REFERENCE_TABLES = new Set(["location", "idea"]);

/** 子の行の列のうち、自由記述で長い文になりがちな列名(外見・体格・口調・方言・呼び名の注釈・来歴など)。
 * 単純な一行入力ではなく textarea にする。読み取り専用表示(ChildListEditor)でも同じ集合を
 * 「1 項目 1 行のまま出す」列として使うので、ここで共有する。 */
export const CHILD_FREEFORM_TEXT_KEYS = new Set(["appearance", "build", "tone", "dialect", "detail", "description"]);

/** 縦にスクロールする一番近い祖先。 */
export function scrollParent(el: HTMLElement): HTMLElement | null {
  for (let node = el.parentElement; node; node = node.parentElement) {
    const overflow = getComputedStyle(node).overflowY;
    if ((overflow === "auto" || overflow === "scroll") && node.scrollHeight > node.clientHeight) return node;
  }
  return null;
}

/** textarea の高さを、中身がちょうど収まる高さにする。 */
function fitHeight(el: HTMLTextAreaElement) {
  // 高さを一度 auto に戻すとページが縮み、外のスクロールが上へ飛ぶので、測る間だけ外のスクロール位置を覚えて戻す。
  // 縮んだ間は外のスクロールバーも消えて欄が広がり、折り返しが減って低く測れるので、幅も止めておく
  const scroller = scrollParent(el);
  const top = scroller?.scrollTop;
  el.style.width = `${el.getBoundingClientRect().width}px`;
  el.style.height = "auto";
  // scrollHeight は枠線を含まないので、box-sizing: border-box では枠線の分を足す
  el.style.height = `${el.scrollHeight + el.offsetHeight - el.clientHeight}px`;
  el.style.width = "";
  if (scroller && top !== undefined) scroller.scrollTop = top;
}

/** textarea の高さを中身に合わせ続ける。文が変わったときと、欄の幅が変わって折り返しが変わったとき
 * (ウィンドウの幅・スクロールバーの出入り・隠れていた欄が出た)に測り直す。
 * `mounted` は、textarea を出したり消したりする所で、出ているかを渡す。 */
export function useFitHeight(ref: RefObject<HTMLTextAreaElement | null>, value: string, mounted = true) {
  useLayoutEffect(() => {
    if (ref.current) fitHeight(ref.current);
  }, [ref, value, mounted]);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let width = 0;
    let frame = 0;
    const observer = new ResizeObserver(() => {
      if (el.offsetWidth === width) return;
      width = el.offsetWidth;
      cancelAnimationFrame(frame);
      // 知らせの中で高さを変えると ResizeObserver のループのエラーになるので、次の描画に回す
      if (width > 0) frame = requestAnimationFrame(() => fitHeight(el));
    });
    observer.observe(el);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, [ref, mounted]);
}

/** プレビューから編集に入るときの、カーソルを置く位置(文の何文字目。分からなければ null)、押した所の画面の高さ(clientY)、
 * 入る前の外のスクロール位置。 */
export type EditStart = { at: number | null; y: number | null; scrollTop: number | null };

const MIRRORED = [
  "boxSizing", "width", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft",
  "borderTopWidth", "borderRightWidth", "borderBottomWidth", "borderLeftWidth",
  "fontFamily", "fontSize", "fontWeight", "fontStyle", "letterSpacing", "lineHeight", "textIndent", "wordBreak", "overflowWrap", "tabSize",
] as const;

/** textarea の中で、pos 文字目の行の上端が欄の上端から何 px 下か。textarea はカーソルの位置を返さないので、
 * 同じ幅・同じ字組みの見えない div に前までの文を写して測る。 */
function caretLineTop(el: HTMLTextAreaElement, pos: number): number {
  const style = getComputedStyle(el);
  const mirror = document.createElement("div");
  for (const key of MIRRORED) mirror.style[key] = style[key];
  Object.assign(mirror.style, { position: "absolute", visibility: "hidden", whiteSpace: "pre-wrap", top: "0", left: "-9999px" });
  mirror.textContent = el.value.slice(0, pos);
  const mark = document.createElement("span");
  mark.textContent = "\u200b";
  mirror.appendChild(mark);
  document.body.appendChild(mirror);
  const top = mark.offsetTop;
  mirror.remove();
  return top;
}

/** 固定の高さ・flex を持たず、中身の行数ぶんだけ伸び縮みする textarea(スクロールバーを持たない)。
 * 本文(MarkdownField)・アイデアの呼び名の注釈など、枠の大きさを内容に委ねたい欄で使う。
 * `start` を渡すと、描いた直後にスクロールさせずにフォーカスしてカーソルを置き、押した行が押した所の高さに来るよう外をスクロールする
 * (プレビューとは見出しなどの高さが違うので、入る前のスクロール位置のままだと行がずれる)。 */
export function AutoGrowTextarea({
  value, onChange, className, placeholder, autoFocus, onBlur, start,
}: {
  value: string;
  onChange: (value: string) => void;
  className?: string;
  placeholder?: string;
  autoFocus?: boolean;
  onBlur?: () => void;
  start?: EditStart;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useFitHeight(ref, value);
  // フォーカスは既定で欄の先頭(カーソル)までスクロールするので、スクロールを止めてから位置を戻す
  const startRef = useRef(start);
  useLayoutEffect(() => {
    const el = ref.current;
    const first = startRef.current;
    if (!el || !first) return;
    el.focus({ preventScroll: true });
    if (first.at !== null) el.setSelectionRange(first.at, first.at);
    const scroller = scrollParent(el);
    if (!scroller) return;
    if (first.scrollTop !== null) scroller.scrollTop = first.scrollTop;
    if (first.at !== null && first.y !== null) {
      const half = (parseFloat(getComputedStyle(el).lineHeight) || 0) / 2;
      scroller.scrollTop += el.getBoundingClientRect().top + caretLineTop(el, first.at) + half - first.y;
    }
  }, []);
  return (
    <textarea
      ref={ref}
      className={`auto-grow ${className ?? ""}`}
      value={value}
      placeholder={placeholder}
      autoFocus={autoFocus}
      onChange={(e) => onChange(e.target.value)}
      onBlur={onBlur}
    />
  );
}

type Props = {
  column: ColumnMeta;
  value: unknown;
  onChange: (value: unknown) => void;
  compact?: boolean;
  /** 本文(section)欄を、初めは枠に収まる行数だけ出して畳む(MarkdownField の collapsible) */
  collapsible?: boolean;
  /** 狭い画面で本文(section)欄を画面全体に広げたとき、✓ で閉じて保存する(OpenableText の onSave) */
  onSave?: () => void;
  /** 本文(section)欄を画面全体に広げたとき、db から読み直す(RecordForm の onRefresh) */
  onRefresh?: (discard: string[]) => Promise<void>;
  /** 本文(section)欄を画面全体に広げたとき、見出しの前に添える、どの行の文か(RecordForm の sectionLabel) */
  sectionLabel?: string;
};

function JsonInput({ value, onChange }: { value: unknown; onChange: (v: unknown) => void }) {
  const [text, setText] = useState(value == null ? "" : JSON.stringify(value, null, 2));
  const [error, setError] = useState<string | null>(null);
  // 親が値を差し替えたら(読み直し・戻す)、表示中の文字列も追従させる
  const [shown, setShown] = useState(value);
  if (shown !== value) {
    setShown(value);
    setText(value == null ? "" : JSON.stringify(value, null, 2));
  }
  const commit = () => {
    if (text.trim() === "") {
      setError(null);
      onChange(null);
      return;
    }
    try {
      onChange(JSON.parse(text));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  return (
    <>
      <textarea className="mono" value={text} onChange={(e) => setText(e.target.value)} onBlur={commit} />
      {error && <span className="error">{T.invalidJson(error)}</span>}
    </>
  );
}

/** 本文(section)欄の高さは中身の行数ぶん(すぐ下に続けて出す一覧のために空間を残す) */
export default function FieldInput({ column, value, onChange, compact, collapsible, onSave, onRefresh, sectionLabel }: Props) {
  if (column.readonly) {
    return <div className="readonly">{value == null ? "—" : Array.isArray(value) || typeof value === "object" ? JSON.stringify(value) : String(value)}</div>;
  }

  if (column.type === "id_list" && column.references) {
    return <ReferenceMultiSelect table={column.references} value={(value as number[] | null) ?? []} onChange={onChange} title={column.key} />;
  }
  if (column.references && TREE_REFERENCE_TABLES.has(column.references)) {
    return <TreeReferenceSelect table={column.references} value={(value as number | null) ?? null} nullable={column.nullable} onChange={onChange} title={column.key} />;
  }
  if (column.references) {
    return <ReferenceSelect table={column.references} value={(value as number | null) ?? null} nullable={column.nullable} onChange={onChange} title={column.key} />;
  }
  if (column.choices) {
    // 値がまだ無ければ、選択肢の既定値(column.default)を選んだものとして出す(何も選ばず実行すれば、
    // 入口側もこの既定値を使うので見た目と動きが揃う)
    const shown = (value as string | null) ?? column.default ?? null;
    return (
      <ChoicePicker
        title={column.key}
        choices={column.choices.map((choice) => ({ value: choice, label: choice === column.default ? `${choice} (default)` : choice }))}
        value={shown}
        onChange={onChange}
        emptyLabel={column.nullable ? T.none : undefined}
        placeholder={column.nullable ? column.comment ?? T.none : T.select}
      />
    );
  }
  if (column.type === "boolean") {
    return (
      <label className="check">
        <input type="checkbox" checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} />
        {value ? T.yes : T.no}
      </label>
    );
  }
  if (column.type === "integer" || column.type === "number") {
    return (
      <input
        type="number"
        step={column.type === "integer" ? 1 : "any"}
        value={value == null ? "" : String(value)}
        placeholder={T.record.emptyValue}
        onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
      />
    );
  }
  if (column.type === "json") {
    return <JsonInput value={value} onChange={onChange} />;
  }
  if (column.type === "stamp") {
    return <StampInput value={(value as string | null) ?? null} onChange={onChange} />;
  }
  if (column.section && !compact) {
    const text = (value as string | null) ?? "";
    const editor = column.markdown === false ? (
      <AutoGrowTextarea className="section" value={text} onChange={onChange} />
    ) : (
      <MarkdownField value={text} onChange={onChange} collapsible={collapsible} />
    );
    return (
      <OpenableText
        title={T.record.sectionTitles[column.key] ?? column.key}
        label={sectionLabel}
        value={text}
        onChange={onChange}
        onSave={onSave}
        onRefresh={onRefresh && (() => onRefresh([column.key]))}
      >
        {editor}
      </OpenableText>
    );
  }
  if (!compact && CHILD_FREEFORM_TEXT_KEYS.has(column.key)) {
    return (
      <AutoGrowTextarea
        value={(value as string | null) ?? ""}
        onChange={(v) => onChange(v === "" && column.nullable ? null : v)}
      />
    );
  }
  return <input type="text" value={(value as string | null) ?? ""} placeholder={T.record.emptyValue} onChange={(e) => onChange(e.target.value === "" && column.nullable ? null : e.target.value)} />;
}
