"use client";

import { useEffect, useState, type MouseEvent } from "react";
import { T } from "@/lib/text";

/** グラフに出す話。visible は、上の欄で今見えているか */
export type ChartEpisode = { id: number; title: string; letters: number; written: boolean; characterIds: number[]; visible: boolean };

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
const KIND_KEY = "overview-chart-kind";

type Kind = "appearances" | "letters";
const KINDS: Kind[] = ["appearances", "letters"];

/** 見取り図の下に出す棒グラフ。人物ごとの登場回数(上の欄で見えている話だけを数え、スクロールすると数え直す)と、
 * 話ごとの本文の字数(章の全部の話を時刻の順に並べ、見えていない話は薄くする)を切り替える */
export default function AppearanceChart({ episodes, characterName, showTip, hideTip }: Props) {
  const [open, setOpen] = useState(true);
  const [kind, setKind] = useState<Kind>("appearances");
  useEffect(() => {
    try {
      setOpen(localStorage.getItem(STORAGE_KEY) !== "closed");
      if (localStorage.getItem(KIND_KEY) === "letters") setKind("letters");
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

  const choose = (next: Kind) => {
    setKind(next);
    try {
      localStorage.setItem(KIND_KEY, next);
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
  const written = episodes.filter((episode) => episode.letters > 0);
  const longest = Math.max(1, ...written.map((episode) => episode.letters));
  const average = written.reduce((sum, episode) => sum + episode.letters, 0) / Math.max(1, written.length);

  if (episodes.length === 0) return null;
  return (
    <section className={`appearance-chart ${open ? "open" : ""}`}>
      <div className="appearance-chart-head">
        <button type="button" className="appearance-chart-toggle" aria-expanded={open} onClick={toggle}>
          <span aria-hidden="true">{open ? "▾" : "▸"}</span> {T.overview.chart.title}
        </button>
        {open && (
          <span className="segmented" role="group">
            {KINDS.map((each) => (
              <button key={each} type="button" aria-pressed={kind === each} onClick={() => choose(each)}>
                {T.overview.chart.kind[each]}
              </button>
            ))}
          </span>
        )}
        <span className="hint">
          {open && kind === "letters" ? T.overview.chart.average(Math.round(average), written.length) : T.overview.chart.inView(visible.length, episodes.length)}
        </span>
        {open && kind === "appearances" && visible.some((episode) => !episode.written) && (
          <span className="appearance-chart-key hint">
            <span className="appearance-chart-planned" />
            {T.overview.chart.planned}
          </span>
        )}
      </div>
      {open && kind === "letters" && (
        <ul className="appearance-chart-bars">
          {episodes.map((episode) => {
            const lines = [`ep${episode.id} ${episode.title}`, episode.letters > 0 ? T.record.letters(episode.letters) : T.overview.chart.planned];
            return (
              <li
                key={episode.id}
                className={episode.visible ? "" : "none"}
                aria-label={lines.join(", ")}
                onMouseMove={(e) => showTip(e, lines)}
                onMouseLeave={hideTip}
              >
                <div className="appearance-chart-bar">
                  <span className="appearance-chart-count">{episode.letters > 0 ? T.overview.chart.thousands(episode.letters) : ""}</span>
                  {episode.letters > 0 && <span className="appearance-chart-written" style={{ height: `${(episode.letters / longest) * 100}%` }} />}
                </div>
                <span className="appearance-chart-label">{episode.id}</span>
              </li>
            );
          })}
        </ul>
      )}
      {open && kind === "appearances" && (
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
