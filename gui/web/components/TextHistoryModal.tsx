"use client";

import { useEffect, useMemo, useState } from "react";
import { readTextHistory, type TextVersion } from "@/lib/api";
import { withoutRuby } from "@/lib/ruby";
import { T } from "@/lib/text";
import { diffLines, diffParts, restoreBlock, type DiffPart } from "@/lib/textDiff";
import Modal from "./Modal";

const PAGE = 10;
// 同じ段落が続く所は、変わった所の前後だけを残して畳む
const CONTEXT = 1;

type Props = {
  table: "episode" | "plot";
  id: number;
  title: string;
  /** 画面で編集中の文 */
  value: string;
  /** 戻した文を画面の欄に入れる。保存はしない(ふだんの Save で保存し、Revert で取り消せる) */
  onChange: (text: string) => void;
  onClose: () => void;
};

const Parts = ({ parts }: { parts: DiffPart[] }) => parts.map((part, i) => (part.only ? <mark key={i}>{part.text}</mark> : part.text));

function SameLines({ lines, first, last }: { lines: string[]; first: boolean; last: boolean }) {
  const [open, setOpen] = useState(false);
  const head = first ? 0 : CONTEXT;
  const tail = last ? 0 : CONTEXT;
  if (open || lines.length <= head + tail + 1) return <div className="text-history-same">{lines.join("\n")}</div>;
  return (
    <>
      {head > 0 && <div className="text-history-same">{lines.slice(0, head).join("\n")}</div>}
      <button type="button" className="ghost text-history-fold" onClick={() => setOpen(true)}>
        {T.textHistory.same(lines.length - head - tail)}
      </button>
      {tail > 0 && <div className="text-history-same">{lines.slice(-tail).join("\n")}</div>}
    </>
  );
}

/** 話の本文・プロットの文の、置き換えられた前の文を選び、今の文との違いを並べて見る。全部か、変わった所ごとに戻せる。 */
export default function TextHistoryModal({ table, id, title, value, onChange, onClose }: Props) {
  const [versions, setVersions] = useState<TextVersion[] | null>(null);
  const [count, setCount] = useState(PAGE);
  const [picked, setPicked] = useState<number | null>(null);
  // 戻す前の、画面の文。戻したあとの取り消しに使う
  const [undo, setUndo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let stale = false;
    readTextHistory(table, id, count).then(
      (rows) => !stale && setVersions(rows),
      (e) => !stale && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      stale = true;
    };
  }, [table, id, count]);

  const version = versions?.find((each) => each.id === picked) ?? versions?.[0];
  const blocks = useMemo(() => (version ? diffLines(version.text, value) : []), [version, value]);
  const changes = blocks.filter((block) => !block.same).length;

  const restore = (text: string) => {
    setUndo(value);
    onChange(text);
  };

  return (
    <Modal
      title={title}
      onClose={onClose}
      wide
      actions={
        version && (
          <>
            <span className="meta">{changes === 0 ? T.textHistory.noChanges : T.textHistory.changes(changes)}</span>
            {undo !== null && (
              <>
                <span className="meta">{T.textHistory.restored}</span>
                <button
                  type="button"
                  className="ghost"
                  onClick={() => {
                    onChange(undo);
                    setUndo(null);
                  }}
                >
                  {T.textHistory.undo}
                </button>
              </>
            )}
            <span className="spacer" />
            <button type="button" disabled={changes === 0} onClick={() => restore(version.text)}>
              {T.textHistory.restoreAll}
            </button>
          </>
        )
      }
    >
      <div className="text-history">
        {error && <div className="status error">{error}</div>}
        {!error && !versions && <div className="status info">{T.loading}</div>}
        {versions?.length === 0 && <div className="status info">{T.textHistory.none}</div>}
        {version && versions && (
          <>
            <ul className="text-history-versions">
              {versions.map((each) => (
                <li key={each.id}>
                  <button type="button" className="ghost" aria-pressed={each.id === version.id} onClick={() => setPicked(each.id)}>
                    {T.textHistory.until(new Date(each.created_at))}
                    <span className="hint">{T.record.letters(withoutRuby(each.text).length)}</span>
                  </button>
                </li>
              ))}
              {versions.length === count && (
                <li>
                  <button type="button" className="ghost" onClick={() => setCount(count + PAGE)}>
                    {T.textHistory.more}
                  </button>
                </li>
              )}
            </ul>
            <div className="text-history-diff" key={version.id}>
              <div className="text-history-heads">
                <span>{T.textHistory.before}</span>
                <span>{T.textHistory.after}</span>
              </div>
              {blocks.map((block, i) => {
                if (block.same) return <SameLines key={i} lines={block.lines} first={i === 0} last={i === blocks.length - 1} />;
                const [before, after] = diffParts(block.before.join("\n"), block.after.join("\n"));
                return (
                  <div key={i} className="text-history-change">
                    <div className="before" data-label={T.textHistory.before}><Parts parts={before} /></div>
                    <div className="after" data-label={T.textHistory.after}><Parts parts={after} /></div>
                    <button type="button" className="ghost" title={T.textHistory.restoreHint} onClick={() => restore(restoreBlock(blocks, i))}>
                      {T.textHistory.restore}
                    </button>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
