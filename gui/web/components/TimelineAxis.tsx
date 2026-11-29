"use client";

import type { MouseEvent, ReactNode } from "react";
import { fromDayNumber, formatStamp, type Calendar } from "@/lib/stamp";
import { T } from "@/lib/text";
import { GAP_PX, skipUnits, type Gap, type Scale, type Tick } from "@/lib/timelineAxis";

/**
 * 時間の軸を持つ画面(話・出来事のタイムライン、見取り図)の、列の後ろに一枚で重ねる目盛りの線と詰めた帯。
 * children は線の上に重ねる帯など(見取り図の、開いた話の期間)
 */
export function TimelineLines({ scale, ticks, children }: { scale: Scale | null; ticks: Tick[]; children?: ReactNode }) {
  return (
    <div className="timeline-lines">
      {scale?.gaps.map((g) => (
        <div key={g.from} className="timeline-gap" style={{ top: g.y, height: GAP_PX }} />
      ))}
      {ticks.map((tick) => (
        <div key={tick.at} className={`timeline-grid ${tick.major ? "major" : ""}`} style={{ top: scale?.toY(tick.at) }} />
      ))}
      {children}
    </div>
  );
}

type AxisProps = {
  scale: Scale | null;
  ticks: Tick[];
  calendar: Calendar | null;
  /** 詰めた帯の吹き出しの一行目(何が無いから詰めたか) */
  gapTitle: string;
  showTip: (e: MouseEvent, lines: string[]) => void;
  hideTip: () => void;
};

/** 左端の時間の軸。目盛りの時刻と、詰めた帯(乗せると詰めた期間を吹き出しに出す)を描く */
export function TimelineAxis({ scale, ticks, calendar, gapTitle, showTip, hideTip }: AxisProps) {
  const gapLines = (g: Gap) => [
    gapTitle,
    `${formatStamp(fromDayNumber(g.from, calendar))} – ${formatStamp(fromDayNumber(g.to, calendar))}`,
  ];
  return (
    <div className="timeline-axis" style={{ height: scale?.height }}>
      {scale?.gaps.map((g) => (
        <div
          key={g.from}
          className="timeline-gap"
          style={{ top: g.y, height: GAP_PX }}
          onMouseMove={(e) => showTip(e, gapLines(g))}
          onMouseLeave={hideTip}
        >
          {T.timeline.skipped(g.to - g.from, ...skipUnits(calendar))}
        </div>
      ))}
      {ticks.map((tick) => (
        <div key={tick.at} className={`timeline-tick ${tick.major ? "major" : ""}`} style={{ top: scale?.toY(tick.at) }}>
          {tick.label}
        </div>
      ))}
    </div>
  );
}
