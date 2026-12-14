"use client";

import { useEffect, useState, type ReactNode } from "react";
import type { Rec, TableMeta } from "@/lib/api";
import ChildListEditor, { type ExtraColumn } from "./ChildListEditor";
import EpisodeCharacters from "./EpisodeCharacters";
import FieldInput from "./FieldInput";
import { Spec } from "./Hint";
import { childListHint, columnHint } from "@/lib/hint";
import { useLocationCharacterIds } from "@/lib/locationCharacters";
import { ageAt } from "@/lib/stamp";
import { T } from "@/lib/text";

/** 期間ごとの居場所・パラメータの開始・終了それぞれの隣に、その時点の人物の年齢を出す(人物の start が生年)。
 * 年齢は人物固有の概念なので、人物テーブルの期間子リストにだけ足す。 */
function ageColumns(birth: unknown): ExtraColumn[] {
  return [
    { key: "start_age", after: "start", label: T.record.ageAt, render: (row) => formatAge(ageAt(birth, row.start)) },
    { key: "end_age", after: "end", label: T.record.ageAt, render: (row) => formatAge(ageAt(birth, row.end)) },
  ];
}

function formatAge(age: number | null): string {
  return age === null ? "—" : String(age);
}

/** 来歴の始まりの隣に、その時点の歳を出す(時期が未定・生年が無いときは出さない)。 */
export function historyAgeColumns(birth: unknown): ExtraColumn[] {
  return [{
    key: "start_age", after: "start", label: T.record.ageAt,
    render: (row) => {
      const age = ageAt(birth, row.start);
      return age === null ? null : T.record.ageInYear(age);
    },
  }];
}

/** 人物の来歴に足す行の知る相手。API が knowers の無い新しい行を本人だけが知る行にするのと揃え、画面でも本人を出しておく
 * (本人を出さずに知る相手を足すと、本人の知らない行になる)。まだ id の無い人物は API の既定に任せる。 */
function selfKnowers(id: unknown): Rec[] | undefined {
  return typeof id === "number" ? [{ knower_id: id, location_id: null, start: null }] : undefined;
}

/** 人物を選ぶ欄をモーダルの部品(`EpisodeCharacters`)で出すとき、そのモーダルの見出し。それ以外の欄は undefined。 */
function characterModalTitle(table: string, key: string): string | undefined {
  if (table === "event" && key === "character_ids") return T.episodeCharacters.eventModalTitle;
  if (table === "plot" && key === "character_ids") return T.episodeCharacters.plotModalTitle;
  if (table === "plot" && key === "mentioned_character_ids") return T.episodeCharacters.plotMentionedModalTitle;
  return undefined;
}

type Props = {
  meta: TableMeta;
  value: Rec;
  onChange: (value: Rec) => void;
  mode: "create" | "edit";
  /** 見出しの名前(label_column の欄。クリックで直せる)の右に添えるもの(テーブル名・id など) */
  titleNote?: ReactNode;
  /** 見出しの名前のすぐ右に置くもの(画面の解説の「?」) */
  titleHelp?: ReactNode;
  /** 見出しの下に置くもの(保存の結果・エラーなど) */
  header?: ReactNode;
  /** 上段の欄の右に置くもの(関連の一覧・話のプロットなど) */
  side?: ReactNode;
  /** 見出しの右に置く保存系のボタン列 */
  actions?: ReactNode;
  /** 上段の欄の右、side の下に置くもの(作品の話の一覧など) */
  aside?: ReactNode;
  /** フォームに並べない列(別の口で直す列) */
  hidden?: string[];
  /** 狭い画面で本文(section)欄を画面全体に広げたとき、✓ で閉じて保存する */
  onSave?: () => void;
  /** 本文(section)欄を画面全体に広げたときの ↻ で、`discard` の欄の書きかけを捨てて db から読み直す */
  onRefresh?: (discard: string[]) => Promise<void>;
  /** 本文(section)欄を画面全体に広げたとき、見出しの前に添える、どの行の文か(話のタイトルと番号) */
  sectionLabel?: string;
};

/** 見出しとして出す名前の欄。クリックすると入力欄になり、Enter・Esc・フォーカスが外れると見出しに戻る。 */
function EditableTitle({ value, placeholder, onChange }: { value: string; placeholder: string; onChange: (value: string) => void }) {
  const [editing, setEditing] = useState(false);
  if (editing) {
    return (
      <input
        type="text"
        className="title-input"
        autoFocus
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        onBlur={() => setEditing(false)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === "Escape") e.currentTarget.blur();
        }}
      />
    );
  }
  return (
    <h1 className={`title-editable ${value ? "" : "empty"}`} title={T.record.clickToEdit} onClick={() => setEditing(true)}>
      {value || placeholder}
    </h1>
  );
}

/** 上段を畳んだかを覚える localStorage の key。表・行をまたいで同じ畳み方にする */
const FOLD_KEY = "record-top-folded";

/** 上段(欄・関連)の畳み方。サーバーで描く初めの HTML と食い違わないよう、localStorage は描いたあとで読む。 */
function useFolded(): [boolean, () => void] {
  const [folded, setFolded] = useState(false);
  useEffect(() => {
    try {
      setFolded(localStorage.getItem(FOLD_KEY) === "1");
    } catch {
      // 使えない localStorage は、開いた状態として扱う
    }
  }, []);
  const toggle = () => {
    setFolded((prev) => {
      try {
        localStorage.setItem(FOLD_KEY, prev ? "0" : "1");
      } catch {
        // 覚えられなくても、この画面の中では畳める
      }
      return !prev;
    });
  };
  return [folded, toggle];
}

/** スキーマの列の情報(`/api/tables`)から組み立てるフォーム。値は親が持つ。
 * 上から、見出しと保存のボタン、欄(と右に side・aside)の上段、本文(section の列)の下段と縦に積む。
 * 上段は高さを抑えて中でスクロールし、下段の本文が残りの高さを全幅で使う。上段は畳める。 */
export default function RecordForm({ meta, value, onChange, mode, titleNote, titleHelp, header, side, actions, aside, hidden, onSave, onRefresh, sectionLabel }: Props) {
  const set = (key: string, v: unknown) => onChange({ ...value, [key]: v });
  const columns = meta.columns.filter((column) => (mode === "create" ? column.key !== "id" && !column.readonly : !column.create_only)
    && !hidden?.includes(column.key));
  // 名前の欄は見出しで直し、id は見出しの横に出すので、フォームには並べない
  const titleColumn = columns.find((c) => c.key === meta.label_column && c.type === "string" && !c.section && !c.readonly);
  // 名前の欄を直せない表(話の題はプロットが持つ)は、見出しに出すだけにする
  const fixedTitleColumn = titleColumn || mode === "create" ? undefined
    : meta.columns.find((c) => c.key === meta.label_column && c.readonly);
  const fixedTitle = fixedTitleColumn ? ((value[fixedTitleColumn.key] as string | null) ?? "") : null;
  const plain = columns.filter((c) => !c.section && c !== titleColumn && c.key !== "id");
  const sections = columns.filter((c) => c.section);
  // display が "flow" の子リスト(アイデアの呼び名など)は本文(section)の下に続けて出す。それ以外は左の欄に並べる
  const sideChildLists = meta.child_lists.filter((c) => c.display !== "flow");
  const flowChildLists = meta.child_lists.filter((c) => c.display === "flow");
  // episode の視点の人物は、絞り込み欄が空ならフォームの場所・時刻にいる人物だけを候補に出す
  const locationCharacterIds = useLocationCharacterIds(
    value.location_id,
    value.start,
    meta.name === "episode",
    value.story_id,
  );
  // 人物の本文は欄が多く長いので、初めは枠に収まる行数だけ出して畳む
  const collapsible = meta.name === "character";
  const [folded, toggleFolded] = useFolded();
  const extra = side !== undefined || aside !== undefined;

  const flowLists = (
    <>
      {flowChildLists.map((child) => (
        <div key={child.name} className="field wide">
          <label>
            <Spec hint={childListHint(child)}>{child.name}</Spec>
          </label>
          <ChildListEditor
            meta={child}
            rows={(value[child.name] as Rec[] | undefined) ?? []}
            onChange={(rows) => set(child.name, rows)}
            extraColumns={meta.name === "character" && child.name === "histories" ? historyAgeColumns(value.start) : undefined}
            newRowKnowers={meta.name === "character" && child.name === "histories" ? selfKnowers(value.id) : undefined}
          />
        </div>
      ))}
    </>
  );

  return (
    <div className={`record stack ${folded ? "folded" : ""} ${sections.length || flowChildLists.length ? "" : "no-text"}`}>
      <div className="record-head">
        <div className="record-header">
          <div className="title-line">
            {titleColumn && (
              <EditableTitle
                value={(value[titleColumn.key] as string | null) ?? ""}
                placeholder={titleColumn.required ? `${titleColumn.key} (${T.required})` : titleColumn.key}
                onChange={(v) => set(titleColumn.key, v === "" && titleColumn.nullable ? null : v)}
              />
            )}
            {fixedTitle !== null && <h1 className="title-fixed">{fixedTitle}</h1>}
            {titleHelp}
            {titleNote && <span className="hint">{titleNote}</span>}
            <button className="ghost record-fold" onClick={toggleFolded} aria-expanded={!folded}>
              {folded ? T.record.showFields : T.record.hideFields}
            </button>
          </div>
          {header}
        </div>
        {actions && <div className="record-actions">{actions}</div>}
      </div>
      {!folded && (
        <div className={`record-top ${extra ? "has-extra" : ""}`}>
          <div className="record-fields">
            <div className="form">
              {plain.map((column) => (
                <div key={column.key} className={`field ${column.type === "json" || characterModalTitle(meta.name, column.key) ? "wide" : ""}`}>
                  <label>
                    <Spec hint={columnHint(column)}>{column.key}</Spec>
                    {column.required && <span className="hint">{T.required}</span>}
                  </label>
                  {characterModalTitle(meta.name, column.key) ? (
                    // 全人物のチェック欄は縦に長く、下の本文を押し縮めるので、ボタンからモーダルで選ぶ。
                    // 並んだ名前を押すと、話の画面と同じく、その人物を出来事の時刻・プロットの開始の時点で見るモーダルを開く
                    <div className="episode-characters-field">
                      <EpisodeCharacters
                        characterIds={(value[column.key] as number[] | null) ?? []}
                        onChange={(ids) => set(column.key, ids)}
                        episodeStart={meta.name === "event" ? value.time : value.start}
                        episodeStoryId={value.story_id}
                        modalTitle={characterModalTitle(meta.name, column.key)}
                      />
                    </div>
                  ) : (
                    <FieldInput column={column} value={value[column.key]} onChange={(v) => set(column.key, v)}
                      defaultIds={column.key === "viewpoint_character_id" ? locationCharacterIds : null} />
                  )}
                </div>
              ))}
            </div>
            {sideChildLists.map((child) => (
              <div key={child.name} className="field wide" style={{ marginTop: "1rem" }}>
                <label>
                  <Spec hint={childListHint(child)}>{child.name}</Spec>
                </label>
                <ChildListEditor
                  meta={child}
                  rows={(value[child.name] as Rec[] | undefined) ?? []}
                  onChange={(rows) => set(child.name, rows)}
                  extraColumns={child.display === "periodic" && meta.name === "character" ? ageColumns(value.start) : undefined}
                />
              </div>
            ))}
          </div>
          {extra && (
            <div className="record-extra">
              {side}
              {aside}
            </div>
          )}
        </div>
      )}
      {(sections.length > 0 || flowChildLists.length > 0) && (
        <div className="record-text">
          {sections.map((column) => (
            <div key={column.key} className={`field section ${flowChildLists.length > 0 || collapsible ? "auto" : ""}`}>
              <label>
                <Spec hint={columnHint(column)}>{column.key}</Spec>
              </label>
              <FieldInput column={column} value={value[column.key]} onChange={(v) => set(column.key, v)}
                autoHeight={flowChildLists.length > 0} collapsible={collapsible} onSave={onSave} onRefresh={onRefresh} sectionLabel={sectionLabel} />
            </div>
          ))}
          {flowLists}
        </div>
      )}
    </div>
  );
}

/** 足すときの初期値。boolean は false、それ以外は空。 */
export function emptyRecord(meta: TableMeta): Rec {
  const record: Rec = {};
  for (const column of meta.columns) {
    if (column.key === "id" || column.readonly) continue;
    record[column.key] = column.type === "boolean" ? false : column.type === "id_list" ? [] : null;
  }
  for (const child of meta.child_lists) record[child.name] = [];
  return record;
}
