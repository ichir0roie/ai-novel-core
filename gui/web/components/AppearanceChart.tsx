"use client";

import { useEffect, useState, type MouseEvent } from "react";
import { T } from "@/lib/text";

/** 登場人物を数える話。visible は、上の欄で今見えているか */
export type ChartEpisode = { id: number; written: boolean; characterIds: number[]; visible: boolean };

type Props = {
  /** 時刻の順に並べた、章の話 */
  episodes: ChartEpisode[];
  characterName: (id: number) => string;
  showTip: (e: MouseEvent, lines: string[]) => void;
  hideTip: () => void;
};

// 棒の下に出す名前の字数。全部の名前は吹き出しで出す
const LABEL_CHARS = 2;
// 吹き出しに並べる話の id の数の上限
const TIP_EPISODES = 20;
const STORAGE_KEY = "overview-chart";

/** 見取り図の下に出す、人物ごとの登場回数の棒。上の欄で見えている話だけを数え、スクロールすると数え直す */
export default function AppearanceChart({ episodes, characterName, showTip, hideTip }: Props) {
  const [open, setOpen] = useState(true);
  useEffect(() => {
    try {
      setOpen(localStorage.getItem(STORAGE_KEY) !== "closed");
    } catch {
      // 読めなければ開いて出す
    }
  }, []);
  const toggle = () => {
    setOpen(!open);
    try {
      localStorage.setItem(STORAGE_KEY, open ? "closed" : "open");
    } catch {
      // 覚えられなくても、この画面の中では効く
    }
  };

  // 並びは章の全部の話での登場回数の多い順。見えている範囲の数で並べると、スクロールのたびに棒が入れ替わる
  const totals = new Map<number, number>();
  for (const episode of episodes) for (const id of episode.characterIds) totals.set(id, (totals.get(id) ?? 0) + 1);
  const visible = episodes.filter((episode) => episode.visible);
  const bars = [...totals]
    .sort(([a, x], [b, y]) => y - x || a - b)
    .map(([id, total]) => {
      const appears = visible.filter((episode) => episode.characterIds.includes(id));
      return { id, name: characterName(id), total, appears, written: appears.filter((episode) => episode.written).length };
    });
  const max = Math.max(1, ...bars.map((bar) => bar.appears.length));

  if (episodes.length === 0) return null;
  return (
    <section className={`appearance-chart ${open ? "open" : ""}`}>
      <div className="appearance-chart-head">
        <button type="button" className="appearance-chart-toggle" aria-expanded={open} onClick={toggle}>
          <span aria-hidden="true">{open ? "▾" : "▸"}</span> {T.overview.chart.title}
        </button>
        <span className="hint">{T.overview.chart.inView(visible.length, episodes.length)}</span>
        {open && visible.some((episode) => !episode.written) && (
          <span className="appearance-chart-key hint">
            <span className="appearance-chart-planned" />
            {T.overview.chart.planned}
          </span>
        )}
      </div>
      {open && (
        <ul className="appearance-chart-bars">
          {bars.map(({ id, name, total, appears, written }) => {
            const planned = appears.length - written;
            const lines = [
              name,
              T.overview.chart.count(appears.length, visible.length),
              planned > 0 ? T.overview.chart.plannedCount(planned) : "",
              T.overview.chart.total(total),
              appears
                .slice(0, TIP_EPISODES)
                .map((episode) => `ep${episode.id}`)
                .join(", ") + (appears.length > TIP_EPISODES ? ", …" : ""),
            ];
            return (
              <li
                key={id}
                className={appears.length === 0 ? "none" : ""}
                aria-label={lines.filter(Boolean).join(", ")}
                onMouseMove={(e) => showTip(e, lines)}
                onMouseLeave={hideTip}
              >
                <div className="appearance-chart-bar">
                  <span className="appearance-chart-count">{appears.length}</span>
                  {planned > 0 && <span className="appearance-chart-planned" style={{ height: `${(planned / max) * 100}%` }} />}
                  {written > 0 && <span className="appearance-chart-written" style={{ height: `${(written / max) * 100}%` }} />}
                </div>
                <span className="appearance-chart-label">{[...name].slice(0, LABEL_CHARS).join("")}</span>
              </li>
            );
          })}
          {bars.length === 0 && <li className="hint">{T.overview.chart.noCharacters}</li>}
        </ul>
      )}
    </section>
  );
}
