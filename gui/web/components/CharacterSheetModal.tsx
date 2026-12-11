"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Spec } from "@/components/Hint";
import Modal from "@/components/Modal";
import { readEntrance, type ColumnMeta, type RunResult } from "@/lib/api";
import { columnHint } from "@/lib/hint";
import { tableMeta } from "@/lib/meta";
import { ageAt } from "@/lib/stamp";
import { T } from "@/lib/text";

type History = { start: string | null; description: string };

/** `character.read_character.ReadCharacter` の結果。人物の列に、`time` の時点で重ねたパラメータが同じ段に並ぶ
 * (`data_access_logic/character/reading.py` の `CharacterSheet`)。 */
type CharacterSheet = Record<string, unknown> & {
  name: string | null;
  start: string | null;
  end: string | null;
  // 人物の芯(説明・meme・行動原理・plot)
  text: string | null;
  // `time` の時点までに起きた行だけ(時点が無ければ、時期の決まっていない行も含めてすべて)
  histories: History[];
  location: { location_id: number; location_name: string | null } | null;
};

// 人物の列のうち、シートの頭に出すもの
const SHEET_KEYS = ["id", "name", "kind", "main_character"];

function shown(value: unknown): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? T.yes : T.no;
  return String(value);
}

/** 性格の軸(無/低/並/高/必)を、選択肢の何段目かで塗る。 */
function LevelMeter({ column, value }: { column: ColumnMeta; value: unknown }) {
  const choices = column.choices ?? [];
  const level = choices.indexOf(String(value));
  return (
    <div className="sheet-level">
      <span className="sheet-level-label"><Spec hint={columnHint(column)}>{column.key}</Spec></span>
      <span className="sheet-level-cells">
        {choices.map((choice, i) => (
          <span key={choice} className={`sheet-level-cell ${i <= level ? "on" : ""}`} />
        ))}
      </span>
      <span className="sheet-level-value">{shown(value)}</span>
    </div>
  );
}

/** 人物を `time` の時点で読む(`character.read_character.ReadCharacter`)。 */
export function useCharacterSheet(characterId: number, at: string | null) {
  const [sheet, setSheet] = useState<CharacterSheet | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setSheet(null);
    setError(null);
    readEntrance("character.read_character.ReadCharacter", { character_id: characterId, time: at, count: 0 })
      .then((response) => {
        if (active) setSheet((response as RunResult).result as CharacterSheet);
      })
      .catch((e: Error) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [characterId, at]);

  return { sheet, error };
}

/** 名前に、時点の年齢を添えた見出し。 */
export function characterSheetTitle(sheet: CharacterSheet | null, characterId: number, at: string | null): string {
  if (!sheet) return T.loading;
  const age = ageAt(sheet.start, at);
  return T.nameId(sheet.name && age !== null ? `${sheet.name}(${age})` : sheet.name, characterId);
}

export const timeOf = (time: unknown): string | null => (typeof time === "string" && time.trim() !== "" ? time : null);

/** 人物の基本の列・その時点のパラメータ・来歴。`side` なら横の狭い欄に縦一列で並べ、そうでなければ人物詳細(RecordForm)と同じく
 * 左に欄とパラメータ、右に本文とその下の来歴を置く。 */
export function CharacterSheetBody({ sheet, at, side = false }: { sheet: CharacterSheet; at: string | null; side?: boolean }) {
  const meta = tableMeta("character");
  if (!meta) return null;
  const parameterColumns = (meta.child_lists.find((c) => c.name === "parameters")?.columns ?? [])
    .filter((c) => c.key !== "start" && c.key !== "end");
  const age = ageAt(sheet.start, at);
  // 時点で絞り、早い順に並べるのは core(`histories_at`)
  const histories = sheet.histories ?? [];

  return (
    <div className={side ? "character-sheet side" : "record split character-sheet"}>
      <div className="record-side">
        <h3>{T.characterSheet.record}</h3>
        <dl className="sheet-fields">
          {meta.columns.filter((c) => SHEET_KEYS.includes(c.key)).map((c) => (
            <div key={c.key}>
              <dt><Spec hint={columnHint(c)}>{c.key}</Spec></dt>
              <dd>{shown(sheet[c.key])}</dd>
            </div>
          ))}
          <div>
            <dt>{T.characterSheet.born}</dt>
            <dd>{shown(sheet.start)}</dd>
          </div>
          <div>
            <dt>{T.characterSheet.died}</dt>
            <dd>{shown(sheet.end)}</dd>
          </div>
        </dl>

        <h3>{T.characterSheet.at(at)}</h3>
        <dl className="sheet-fields">
          <div>
            <dt>{T.characterSheet.age}</dt>
            <dd>{shown(age)}</dd>
          </div>
          <div>
            <dt>{T.characterSheet.location}</dt>
            <dd>{sheet.location ? T.nameId(sheet.location.location_name, sheet.location.location_id) : shown(null)}</dd>
          </div>
          {parameterColumns.filter((c) => !c.choices).map((c) => (
            <div key={c.key}>
              <dt><Spec hint={columnHint(c)}>{c.key}</Spec></dt>
              <dd>{shown(sheet[c.key])}</dd>
            </div>
          ))}
        </dl>
        <div className="sheet-levels">
          {parameterColumns.filter((c) => c.choices).map((c) => (
            <LevelMeter key={c.key} column={c} value={sheet[c.key]} />
          ))}
        </div>
      </div>

      <div className="record-text">
        <div className="field section auto">
          <label>text</label>
          <div className="section markdown-preview auto sheet-text">
            {sheet.text ? <ReactMarkdown remarkPlugins={[remarkGfm]}>{sheet.text}</ReactMarkdown> : <span className="hint">{T.characterSheet.noText}</span>}
          </div>
        </div>
        <div className="field wide">
          <label>histories</label>
          {histories.length === 0 ? (
            <span className="hint">{T.characterSheet.noHistory}</span>
          ) : (
            <div className="childlist flow">
              <div className="flowlist">
                {histories.map((history, i) => {
                  const historyAge = ageAt(sheet.start, history.start);
                  return (
                    <div key={i} className="flow-card sheet-history">
                      <div className="flow-line">
                        <span className="flow-index">#{i + 1}</span>
                        <span className="flow-period">{history.start === null ? T.characterSheet.undated : `${history.start.split(" ")[0]} ~`}</span>
                        {historyAge !== null && <span className="flow-period">{T.record.ageInYear(historyAge)}</span>}
                      </div>
                      <div className="flow-detail-text">{history.description}</div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

type Props = {
  characterId: number;
  // 話の開始。この時点のパラメータ・年齢・居場所と、この時点までに起きた来歴を出す
  time: unknown;
  onClose: () => void;
};

/** 人物の基本の列・その時点のパラメータ・来歴を、大きなモーダルで見る(閲覧専用)。左右それぞれがスクロールする(モーダル全体はスクロールしない)。 */
export default function CharacterSheetModal({ characterId, time, onClose }: Props) {
  const at = timeOf(time);
  const { sheet, error } = useCharacterSheet(characterId, at);

  const actions = (
    <>
      <span className="spacer" />
      <Link href={`/tables/character/${characterId}`}>{T.openRecord}</Link>
    </>
  );

  return (
    <Modal title={characterSheetTitle(sheet, characterId, at)} onClose={onClose} actions={actions} wide>
      {error && <div className="status error">{error}</div>}
      {!sheet ? !error && <div className="status info">{T.loading}</div> : <CharacterSheetBody sheet={sheet} at={at} />}
    </Modal>
  );
}
