"use client";

import { useEffect, useMemo, useState, type MouseEvent } from "react";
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
  posted: boolean;
  characterIds: number[];
  mentionedIds: number[];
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

// 列の幅(px)。話が少なくても広げすぎず、多ければ横にスクロールする
const COLUMN_MIN = 14;
const COLUMN_MAX = 40;
// 話の番号をすべての列に出す話の数の上限。これより多ければ LABEL_STEP 話ごとに出す(狭い列では番号どうしが重なる)
const ALL_LABELS_MAX = 24;
const LABEL_STEP = 5;
const STORAGE_KEY = "overview-chart";

type Sort = "count" | "away";
// away は最後に登場した話のあとに続く、本文のある話の数。登場する話にまだ本文が無ければ null
type Row = { id: number; name: string; appears: Set<number>; mentioned: Set<number>; first: number; last: number; away: number | null };

/** 人物ごとの行。一度も登場しない(名前だけ出る)人物は並べない */
function rowsOf(episodes: ChartEpisode[], characterName: (id: number) => string): Row[] {
  const appears = new Map<number, number[]>();
  const mentioned = new Map<number, number[]>();
  const add = (map: Map<number, number[]>, id: number, index: number) => map.set(id, [...(map.get(id) ?? []), index]);
  episodes.forEach((episode, index) => {
    for (const id of episode.characterIds) add(appears, id, index);
    for (const id of episode.mentionedIds) add(mentioned, id, index);
  });
  return [...appears].map(([id, indexes]) => {
    const written = indexes.filter((index) => episodes[index].letters > 0);
    const lastWritten = written.at(-1) ?? -1;
    return {
      id,
      name: characterName(id),
      appears: new Set(indexes),
      mentioned: new Set(mentioned.get(id) ?? []),
      first: indexes[0],
      last: indexes[indexes.length - 1],
      away: written.length === 0 ? null : episodes.filter((episode, index) => index > lastWritten && episode.letters > 0).length,
    };
  });
}

/** 見取り図の下に出す、話の字数の棒と人物の出番の表。話を時刻の順に等間隔の列で並べる */
export default function EpisodeChart({ episodes, characterName, activePlotId, onHover, onOpen, showTip, hideTip }: Props) {
  const [open, setOpen] = useState(true);
  const [sort, setSort] = useState<Sort>("count");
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

  const rows = useMemo(
    () =>
      rowsOf(episodes, characterName).sort(
        (a, b) =>
          (sort === "away" ? (b.away ?? -1) - (a.away ?? -1) : 0) || b.appears.size - a.appears.size || a.first - b.first || a.id - b.id,
      ),
    [episodes, characterName, sort],
  );
  const written = episodes.filter((episode) => episode.letters > 0);
  const average = written.length ? Math.round(written.reduce((sum, one) => sum + one.letters, 0) / written.length) : 0;
  const longest = Math.max(1, ...written.map((one) => one.letters));
  const count = episodes.length;
  const active = episodes.findIndex((one) => one.plotId === activePlotId);
  const leftOf = (index: number) => `${(index / count) * 100}%`;
  const centerOf = (index: number) => `${((index + 0.5) / count) * 100}%`;
  const labelStep = count <= ALL_LABELS_MAX ? 1 : LABEL_STEP;
  // 乗せるたびに画面ごと描き直すので、話 × 人物の数になる丸は組んだものを使い回す
  const dots = useMemo(
    () =>
      new Map(
        rows.map((row) => [
          row.id,
          [...new Set([...row.appears, ...row.mentioned])].map((index) => (
            <span
              key={index}
              className={`episode-chart-dot ${row.appears.has(index) ? "" : "mentioned"} ${episodes[index].letters > 0 ? "" : "planned"}`}
              style={{ left: `${((index + 0.5) / episodes.length) * 100}%` }}
            />
          )),
        ]),
      ),
    [rows, episodes],
  );

  const lines = (index: number, row?: Row): string[] => {
    const episode = episodes[index];
    const list = (ids: number[]) => ids.map(characterName).join(", ");
    return [
      ...(row
        ? [
            `${row.name}: ${row.appears.has(index) ? T.overview.chart.appears : row.mentioned.has(index) ? T.overview.chart.mentioned : "–"}`,
            T.overview.chart.awayCount(row.away),
            "",
          ]
        : []),
      `ep${episode.id} ${episode.title}`,
      episode.letters > 0 ? T.overview.chart.letters(episode.letters) : T.overview.chart.noText,
      episode.period,
      episode.storyName,
      ...(!row && episode.characterIds.length ? [`${T.overview.chart.appears}: ${list(episode.characterIds)}`] : []),
      ...(!row && episode.mentionedIds.length ? [`${T.overview.chart.mentioned}: ${list(episode.mentionedIds)}`] : []),
    ];
  };
  const indexAt = (e: MouseEvent<HTMLElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    return Math.min(count - 1, Math.max(0, Math.floor(((e.clientX - box.left) / box.width) * count)));
  };
  /** 列の帯(棒の欄・人物の行)に乗せる・押す口。印は小さいので、列の幅ごと受ける */
  const track = (row?: Row) => ({
    className: "episode-chart-track",
    style: { minWidth: count * COLUMN_MIN, maxWidth: count * COLUMN_MAX },
    onMouseMove: (e: MouseEvent<HTMLElement>) => {
      const index = indexAt(e);
      onHover(episodes[index].plotId);
      showTip(e, lines(index, row));
    },
    onMouseLeave: () => {
      onHover(null);
      hideTip();
    },
    onClick: (e: MouseEvent<HTMLElement>) => {
      hideTip();
      onOpen(episodes[indexAt(e)].plotId, e);
    },
  });
  /** 列の後ろの、作品の替わり目の線と目立たせる列 */
  const columns = (
    <>
      {episodes.map((episode, index) =>
        index > 0 && episodes[index - 1].storyId !== episode.storyId ? (
          <span key={episode.id} className="episode-chart-story" style={{ left: leftOf(index) }} />
        ) : null,
      )}
      {active >= 0 && <span className="episode-chart-active" style={{ left: leftOf(active), width: `${100 / count}%` }} />}
    </>
  );
  const sortButton = (key: Sort, label: string, hint: string) => (
    <button type="button" className="episode-chart-sort" title={hint} aria-pressed={sort === key} onClick={() => setSort(key)}>
      {label}
    </button>
  );
  const legend = (className: string, label: string) => (
    <span className="episode-chart-key">
      <span className={className} />
      {label}
    </span>
  );

  if (count === 0) return null;
  return (
    <section className="episode-chart">
      <div className="episode-chart-head">
        <button type="button" className="episode-chart-toggle" aria-expanded={open} onClick={toggle}>
          <span aria-hidden="true">{open ? "▾" : "▸"}</span> {T.overview.chart.title}
        </button>
        <span className="hint">{T.overview.chart.averageOf(written.length, average)}</span>
        {open && (
          <span className="episode-chart-legend hint">
            {legend("episode-chart-swatch posted", T.overview.chart.posted)}
            {legend("episode-chart-swatch", T.overview.chart.written)}
            {legend("episode-chart-dot", T.overview.chart.appears)}
            {legend("episode-chart-dot mentioned", T.overview.chart.mentioned)}
          </span>
        )}
      </div>
      {open && (
        <div className="episode-chart-scroll">
          <div className="episode-chart-row bars">
            <div className="episode-chart-name">
              <span className="episode-chart-label">{T.overview.chart.character}</span>
              {sortButton("count", T.overview.chart.count, T.overview.chart.countHint)}
              {sortButton("away", T.overview.chart.away, T.overview.chart.awayHint)}
            </div>
            <div {...track()}>
              {columns}
              <div className="episode-chart-plot">
                {average > 0 && (
                  <span className="episode-chart-average" style={{ bottom: `${(average / longest) * 100}%` }}>
                    <span>{T.overview.chart.average(average)}</span>
                  </span>
                )}
                {episodes.map((episode, index) => (
                  <span
                    key={episode.id}
                    className={`episode-chart-bar ${episode.posted ? "posted" : ""}`}
                    style={{ left: leftOf(index), width: `${100 / count}%`, height: `${(episode.letters / longest) * 100}%` }}
                  />
                ))}
              </div>
              {episodes.map((episode, index) => (
                <button
                  key={episode.id}
                  type="button"
                  className="episode-chart-episode"
                  style={{ left: leftOf(index), width: `${100 / count}%` }}
                  aria-label={lines(index).join(", ")}
                  onFocus={() => onHover(episode.plotId)}
                  onBlur={() => onHover(null)}
                  onClick={(e) => {
                    // 帯の押した位置でなく、この話を開く(キーボードで押すと位置が無い)
                    e.stopPropagation();
                    hideTip();
                    onOpen(episode.plotId, e);
                  }}
                >
                  {index % labelStep === 0 ? episode.id : ""}
                </button>
              ))}
            </div>
          </div>
          {rows.length === 0 && <div className="hint episode-chart-empty">{T.overview.chart.noCharacters}</div>}
          {rows.map((row) => (
            <div key={row.id} className="episode-chart-row">
              <div className="episode-chart-name" title={`${row.name}\n${T.overview.chart.awayCount(row.away)}`}>
                <span className="episode-chart-label">{row.name}</span>
                <span className="episode-chart-number">{row.appears.size}</span>
                <span className={`episode-chart-number ${row.away ? "" : "none"}`}>{row.away ?? "–"}</span>
              </div>
              <div {...track(row)}>
                {columns}
                <span
                  className="episode-chart-span"
                  style={{ left: centerOf(row.first), width: `${((row.last - row.first) / count) * 100}%` }}
                />
                {dots.get(row.id)}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
