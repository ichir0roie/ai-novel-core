"use client";

import { useEffect, useState, type ReactNode } from "react";
import type { Rec, TableMeta } from "@/lib/api";
import ChildListEditor, { type ExtraColumn } from "./ChildListEditor";
import EpisodeCharacters from "./EpisodeCharacters";
import EpisodeText from "./EpisodeText";
import FieldInput from "./FieldInput";
import { Spec } from "./Hint";
import { childListHint, columnHint } from "@/lib/hint";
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
  return typeof id === "number" ? [{ knower_id: id, start: null }] : undefined;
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
  /** 見出しの上のパンくずの行に置くもの(テーブル名・id・前後の行へのボタンなど) */
  titleNote?: ReactNode;
  /** パンくずの行の右端に置く、保存のほかの操作(AI への指示・話を作るなど) */
  tools?: ReactNode;
  /** 見出しの名前のすぐ右に置くもの(画面の解説の「?」) */
  titleHelp?: ReactNode;
  /** 見出しの下に置くもの(保存の結果・エラーなど) */
  header?: ReactNode;
  /** プロパティの下に全幅で置くもの(関連の一覧・話のプロットなど) */
  side?: ReactNode;
  /** 画面の下端に浮かべる保存系のボタン列。直した所があるときだけ渡す */
  actions?: ReactNode;
  /** side の下に全幅で置くもの(作品の話の一覧など) */
  aside?: ReactNode;
  /** フォームに並べない列(別の口で直す列) */
  hidden?: string[];
  /** 狭い画面で本文(section)欄を画面全体に広げたとき、✓ で閉じて保存する */
  onSave?: () => void;
  /** 本文(section)欄を画面全体に広げたときの ↻ で、`discard` の欄の書きかけを捨てて db から読み直す */
  onRefresh?: (discard: string[]) => Promise<void>;
  /** 本文(section)欄を画面全体に広げたとき、見出しの前に添える、どの行の文か(話・プロットの名前と番号) */
  sectionLabel?: string;
  /** 話の本文の、保存してあるルビ付きの文 */
  rubyText?: string;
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

/** 表・行をまたいで覚える画面の切り替え(プロパティを畳む)。サーバーで描く初めの HTML と食い違わないよう、
 * localStorage は描いたあとで読む。 */
function useStoredToggle(key: string): [boolean, () => void] {
  const [on, setOn] = useState(false);
  useEffect(() => {
    try {
      setOn(localStorage.getItem(key) === "1");
    } catch {
      // 使えない localStorage は、切った状態として扱う
    }
  }, [key]);
  const toggle = () => {
    setOn((prev) => {
      try {
        localStorage.setItem(key, prev ? "0" : "1");
      } catch {
        // 覚えられなくても、この画面の中では切り替えられる
      }
      return !prev;
    });
  };
  return [on, toggle];
}

/** スキーマの列の情報(`/api/tables`)から組み立てるフォーム。値は親が持つ。
 * 文書のページの形にする: 画面の幅いっぱいの列に、パンくずと操作、大きな見出し、「名前 | 値」のプロパティの一覧、子リスト・関連、
 * 本文(section の列)を縦に積み、ページ全体をひとつのスクロールにする。本文は中身の行数ぶん伸びる。
 * 保存のボタンは直した所があるときだけ下端に浮かべる。プロパティは畳める。 */
export default function RecordForm({ meta, value, onChange, mode, titleNote, titleHelp, tools, header, side, actions, aside, hidden, onSave, onRefresh, sectionLabel, rubyText }: Props) {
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
  // 人物の本文は欄が多く長いので、初めは枠に収まる行数だけ出して畳む
  const collapsible = meta.name === "character";
  const [folded, toggleFolded] = useStoredToggle("record-props-folded");
  // 表示モード。分割は、本文(section)と flow の子リストだけを右半分に出し、左右を別々にスクロールする(狭い画面では全幅)
  const [splitMode, toggleSplit] = useStoredToggle("record-split");
  const hasText = sections.length > 0 || flowChildLists.length > 0;
  const split = splitMode && hasText;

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

  const text = hasText && (
    <div className="record-text">
      {sections.map((column) => (
        <div key={column.key} className={`field section auto ${collapsible ? "" : "doc-body"}`}>
          <label>
            <Spec hint={columnHint(column)}>{column.key}</Spec>
          </label>
          {meta.name === "episode" && column.key === "main_text" ? (
            <EpisodeText rubyText={rubyText} value={(value[column.key] as string | null) ?? ""} onChange={(v) => set(column.key, v)}
              title={T.record.sectionTitles[column.key] ?? column.key} label={sectionLabel} onSave={onSave}
              onRefresh={onRefresh && (() => onRefresh([column.key]))} />
          ) : (
            <FieldInput column={column} value={value[column.key]} onChange={(v) => set(column.key, v)}
              collapsible={collapsible} onSave={onSave} onRefresh={onRefresh} sectionLabel={sectionLabel} />
          )}
        </div>
      ))}
      {flowLists}
    </div>
  );

  const main = (
    <>
      <div className="doc-topbar">
        <span className="doc-crumbs">{titleNote}</span>
        <span className="doc-tools">
          {hasText && (
            <button type="button" className="doc-layout-toggle" onClick={toggleSplit} aria-pressed={splitMode}
              title={splitMode ? T.record.layoutFullHint : T.record.layoutSplitHint}>
              {splitMode ? T.record.layoutFull : T.record.layoutSplit}
            </button>
          )}
          {tools}
        </span>
      </div>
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
        </div>
        {header}
      </div>
      {plain.length > 0 && (
        <button className="ghost doc-props-toggle" onClick={toggleFolded} aria-expanded={!folded}>
          {folded ? T.record.showFields(plain.length) : T.record.hideFields}
        </button>
      )}
      {!folded && plain.length > 0 && (
        <div className="props">
          {plain.map((column) => {
            const modalTitle = characterModalTitle(meta.name, column.key);
            return (
              <div key={column.key} className="field">
                <label>
                  <Spec hint={columnHint(column)}>{column.key}</Spec>
                  {column.required && <span className="hint">{T.required}</span>}
                </label>
                {modalTitle ? (
                  // 全人物のチェック欄は縦に長く、下の本文を押し縮めるので、ボタンからモーダルで選ぶ。
                  // 並んだ名前を押すと、話の画面と同じく、その人物を出来事の時刻・プロットの開始の時点で見るモーダルを開く
                  <div className="episode-characters-field">
                    <EpisodeCharacters
                      characterIds={(value[column.key] as number[] | null) ?? []}
                      onChange={(ids) => set(column.key, ids)}
                      episodeStart={meta.name === "event" ? value.time : value.start}
                      episodeStoryId={value.story_id}
                      modalTitle={modalTitle}
                    />
                  </div>
                ) : (
                  <FieldInput column={column} value={value[column.key]} onChange={(v) => set(column.key, v)} />
                )}
              </div>
            );
          })}
        </div>
      )}
      {sideChildLists.map((child) => (
        <div key={child.name} className="field wide doc-section">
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
      {side}
      {aside}
    </>
  );

  return (
    <div className={`record doc ${split ? "doc-split" : ""}`}>
      {split ? (
        <div className="doc-page">
          <div className="doc-split-main">{main}</div>
          <div className="doc-split-text">{text}</div>
        </div>
      ) : (
        <div className="doc-page">
          {main}
          {text}
        </div>
      )}
      {actions && <div className="doc-savebar">{actions}</div>}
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
