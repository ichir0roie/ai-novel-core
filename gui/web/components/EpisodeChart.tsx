"use client";

import { useCallback, useEffect, useMemo, useState, type MouseEvent } from "react";
import type { OpenModifiers } from "@/lib/openPage";
import { T } from "@/lib/text";

export type ChartEpisode = {
  id: number;
  plotId: number;
  title: string;
  period: string;
  storyId: number;
  storyName: string;
  letters: number;
  characterIds: number[];
};

type Props = {
  /** 時刻の順に並べた話 */
  episodes: ChartEpisode[];
  characterName: (id: number) => string;
  /** 目立たせる列のプロット(上の欄で乗せている・開いている札) */
  activePlotId: number | null;
  onHover: (plotId: number | null) => void;
  onOpen: (plotId: number, e: OpenModifiers) => void;
  showTip: (e: MouseEvent, lines: string[]) => void;
  hideTip: () => void;
};

// 列の幅の下限(px)。話が多くて欄に収まらなければ、横にスクロールする
const COLUMN_MIN = 14;
// 線の上下に空ける幅と、話の番号の欄の高さ(px)
const PAD_TOP = 10;
const PAD_BOTTOM = 8;
const LABEL_HEIGHT = 16;
// 話の番号どうしが重ならない間隔(px)と、番号を出す話の間隔の候補
const LABEL_WIDTH = 30;
const LABEL_STEPS = [1, 2, 5, 10, 20, 50, 100];
// 色で見分けられる線の数の上限。ランキングのこれより下の人物は灰の線にする(色は globals.css の --series-*)
const COLORS = 8;
// 線に乗せたとみなす、マウスと線の間の長さ(px)
const NEAR = 10;
const STORAGE_KEY = "overview-chart";

// totals は、その話までの累計の登場回数(話の並びと同じ順)。まだ登場していない話は 0
type Row = { id: number; name: string; count: number; first: number; totals: number[]; color: string };

/** 人物ごとの行を、登場回数の多い順に。一度も登場しない(名前だけ出る)人物は並べない */
function rankingOf(episodes: ChartEpisode[], characterName: (id: number) => string): Row[] {
  const appears = episodes.map((episode) => new Set(episode.characterIds));
  return [...new Set(episodes.flatMap((episode) => episode.characterIds))]
    .map((id) => {
      let count = 0;
      const totals = appears.map((ids) => (count += ids.has(id) ? 1 : 0));
      return { id, name: characterName(id), count, first: totals.indexOf(1), totals };
    })
    .sort((a, b) => b.count - a.count || a.first - b.first || a.id - b.id)
    .map((row, rank) => ({ ...row, color: rank < COLORS ? `var(--series-${rank + 1})` : "var(--series-rest)" }));
}

/** 見取り図の下に出す、人物ごとの累計の登場回数の折れ線とランキング。話を時刻の順に等間隔の列で並べる */
export default function EpisodeChart({ episodes, characterName, activePlotId, onHover, onOpen, showTip, hideTip }: Props) {
  const [open, setOpen] = useState(true);
  // 目立たせる人物。乗せている人物、無ければ押して選んだ人物
  const [hovered, setHovered] = useState<number | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  // 折れ線の欄の見えている幅・高さと、横のスクロールの位置(px)
  const [view, setView] = useState({ width: 0, height: 0, left: 0 });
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
  const measure = (element: HTMLElement) =>
    setView({ width: element.clientWidth, height: element.clientHeight, left: element.scrollLeft });
  const scrollRef = useCallback((element: HTMLDivElement | null) => {
    if (!element) return;
    const observer = new ResizeObserver(() => measure(element));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const rows = useMemo(() => rankingOf(episodes, characterName), [episodes, characterName]);
  const count = episodes.length;
  const column = Math.max(COLUMN_MIN, view.width / Math.max(1, count));
  const width = column * count;
  const bottom = Math.max(PAD_TOP, view.height - LABEL_HEIGHT - PAD_BOTTOM);

  // 縦の軸は、見えている列の累計の最小〜最大。横に送ると合わせ直す
  const from = Math.min(count - 1, Math.floor(view.left / column));
  const to = Math.min(count - 1, Math.max(from, Math.ceil((view.left + view.width) / column) - 1));
  const [min, max] = useMemo(() => {
    // 累計は減らないので、行ごとに見えている端だけを見る
    const seen = rows.filter((row) => row.first <= to);
    if (seen.length === 0) return [0, 0];
    return [
      Math.min(...seen.map((row) => row.totals[Math.max(from, row.first)])),
      Math.max(...seen.map((row) => row.totals[to])),
    ];
  }, [rows, from, to]);
  const xOf = useCallback((index: number) => (index + 0.5) * column, [column]);
  const yOf = useCallback(
    (total: number) => (max > min ? bottom - ((total - min) / (max - min)) * (bottom - PAD_TOP) : (PAD_TOP + bottom) / 2),
    [min, max, bottom],
  );

  const known = (id: number | null) => (rows.some((row) => row.id === id) ? id : null);
  const lit = known(hovered) ?? known(picked);
  // 乗せるたびに画面ごと描き直すので、線は組んだものを使い回す。目立たせる線と上位の線を手前に描く
  const lines = useMemo(
    () =>
      [...rows]
        .reverse()
        .sort((a, b) => Number(a.id === lit) - Number(b.id === lit))
        .map((row) => {
          const points = row.totals.slice(row.first).map((total, i) => `${xOf(row.first + i)} ${yOf(total)}`);
          return (
            <path
              key={row.id}
              // 最後の話で初めて出た人物は、長さの無い線の丸い端が点になる
              d={`M ${points[0]} L ${points.join(" L ")}`}
              stroke={row.color}
              className={lit === null ? "" : row.id === lit ? "lit" : "dim"}
            />
          );
        }),
    [rows, lit, xOf, yOf],
  );
  const litRow = rows.find((row) => row.id === lit);
  const written = episodes.filter((episode) => episode.letters > 0);
  const average = written.length ? Math.round(written.reduce((sum, one) => sum + one.letters, 0) / written.length) : 0;
  const active = episodes.findIndex((one) => one.plotId === activePlotId);
  const labelStep = LABEL_STEPS.find((step) => step * column >= LABEL_WIDTH) ?? LABEL_STEPS[LABEL_STEPS.length - 1];

  const tipLines = (index: number, near?: Row): string[] => {
    const episode = episodes[index];
    return [
      ...(near ? [T.overview.chart.total(near.name, near.totals[index])] : []),
      `ep${episode.id} ${episode.title}`,
      episode.letters > 0 ? T.overview.chart.letters(episode.letters) : T.overview.chart.noText,
      episode.period,
      episode.storyName,
      rows
        .filter((row) => episode.characterIds.includes(row.id))
        .map((row) => `${row.name} ${row.totals[index]}`)
        .join(", "),
    ];
  };
  const onPlotMove = (e: MouseEvent<HTMLElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    const index = Math.min(count - 1, Math.max(0, Math.floor((e.clientX - box.left) / column)));
    const y = e.clientY - box.top;
    const distance = (row: Row) => Math.abs(yOf(row.totals[index]) - y);
    const near = rows
      .filter((row) => row.first <= index && distance(row) <= NEAR)
      .reduce<Row | undefined>((best, row) => (best && distance(best) <= distance(row) ? best : row), undefined);
    setHovered(near?.id ?? null);
    onHover(episodes[index].plotId);
    showTip(e, tipLines(index, near));
  };

  if (count === 0) return null;
  return (
    <section className={`episode-chart ${open ? "open" : ""}`}>
      <div className="episode-chart-head">
        <button type="button" className="episode-chart-toggle" aria-expanded={open} onClick={toggle}>
          <span aria-hidden="true">{open ? "▾" : "▸"}</span> {T.overview.chart.title}
        </button>
        <span className="hint">{T.overview.chart.averageOf(written.length, average)}</span>
        {open && written.length < count && (
          <span className="episode-chart-key hint">
            <span className="episode-chart-planned" />
            {T.overview.chart.noText}
          </span>
        )}
      </div>
      {open && (
        <div className="episode-chart-body">
          <ol className="episode-chart-ranking" aria-label={T.overview.chart.ranking}>
            {rows.map((row, rank) => (
              <li key={row.id}>
                <button
                  type="button"
                  className={row.id === lit ? "lit" : ""}
                  title={T.overview.chart.pick}
                  aria-pressed={picked === row.id}
                  onClick={() => setPicked(picked === row.id ? null : row.id)}
                  onMouseEnter={() => setHovered(row.id)}
                  onMouseLeave={() => setHovered(null)}
                >
                  <span className="episode-chart-rank">{rank + 1}</span>
                  <span className="episode-chart-color" style={{ background: row.color }} />
                  <span className="episode-chart-name">{row.name}</span>
                  <span className="episode-chart-count">{row.count}</span>
                </button>
              </li>
            ))}
            {rows.length === 0 && <li className="hint">{T.overview.chart.noCharacters}</li>}
          </ol>
          <div className="episode-chart-axis">
            {rows.length > 0 && <span style={{ top: yOf(max) }}>{max}</span>}
            {max > min && <span style={{ top: yOf(min) }}>{min}</span>}
          </div>
          <div className="episode-chart-scroll" ref={scrollRef} onScroll={(e) => measure(e.currentTarget)}>
            <div
              className="episode-chart-plot"
              style={{ width }}
              onMouseMove={onPlotMove}
              onMouseLeave={() => {
                setHovered(null);
                onHover(null);
                hideTip();
              }}
            >
              {episodes.map((episode, index) => (
                <button
                  key={episode.id}
                  type="button"
                  className={[
                    "episode-chart-episode",
                    episode.letters > 0 ? "" : "episode-chart-planned",
                    index > 0 && episodes[index - 1].storyId !== episode.storyId ? "story" : "",
                    index === active ? "active" : "",
                  ].join(" ")}
                  style={{ left: index * column, width: column }}
                  aria-label={tipLines(index).join(", ")}
                  onFocus={() => onHover(episode.plotId)}
                  onBlur={() => onHover(null)}
                  onClick={(e) => {
                    hideTip();
                    onOpen(episode.plotId, e);
                  }}
                >
                  {index % labelStep === 0 ? episode.id : ""}
                </button>
              ))}
              <svg className="episode-chart-lines" width={width} height={view.height} aria-hidden="true">
                {rows.length > 0 && <line x1={0} x2={width} y1={yOf(max)} y2={yOf(max)} />}
                {max > min && <line x1={0} x2={width} y1={yOf(min)} y2={yOf(min)} />}
                {lines}
                {litRow?.totals.map((total, index) =>
                  total > (litRow.totals[index - 1] ?? 0) ? (
                    <circle key={index} cx={xOf(index)} cy={yOf(total)} r={4} fill={litRow.color} />
                  ) : null,
                )}
              </svg>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
