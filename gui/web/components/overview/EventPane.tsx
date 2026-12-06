"use client";

import { useCallback, useRef, type CSSProperties, type ReactNode, type RefObject } from "react";
import { TimelineLines } from "@/components/TimelineAxis";
import type { Scale, Tick } from "@/lib/timelineAxis";

/** 時間の軸を持つ枠(main)の隣に置く枠の、縦のスクロールを main と揃える */
export function useLinkedPane(mainRef: RefObject<HTMLDivElement | null>) {
  const paneRef = useRef<HTMLDivElement | null>(null);
  /** 枠を出したときに、main の高さから始める */
  const attach = useCallback(
    (element: HTMLDivElement | null) => {
      paneRef.current = element;
      if (element && mainRef.current) element.scrollTop = mainRef.current.scrollTop;
    },
    [mainRef],
  );
  /** 枠をスクロールしたら main も同じ高さにする */
  const onPaneScroll = () => {
    const pane = paneRef.current;
    const main = mainRef.current;
    if (pane && main && main.scrollTop !== pane.scrollTop) main.scrollTop = pane.scrollTop;
  };
  /** main をスクロールしたら呼び、枠を同じ高さにする */
  const follow = (scrollTop: number) => {
    const pane = paneRef.current;
    if (pane && pane.scrollTop !== scrollTop) pane.scrollTop = scrollTop;
  };
  return { attach, onPaneScroll, follow };
}

type Props = {
  /** useLinkedPane の attach と onPaneScroll */
  paneRef: (element: HTMLDivElement | null) => void;
  onPaneScroll: () => void;
  scale: Scale | null;
  ticks: Tick[];
  /** 見出しの行の高さ(px)。左の枠と揃え、同じ時刻を同じ高さに描く */
  head: number;
  /** 列ごとの幅(px)と見出し。children の列と同じ順 */
  columns: { width: number; label: string }[];
  /** プロットと出来事の列(.timeline-col) */
  children: ReactNode;
};

/**
 * 見取り図で話の枠を開いたときの、右の三分の一のプロットと出来事の列。見取り図と同じ列(プロットの札、長い出来事の一覧と出来事の札)で、
 * 開いた話の期間に重なるものだけを置く。
 * 札の名前の sticky が効くよう列ごとにスクロールさせず、枠ごとスクロールさせて縦を左の話の列と揃える
 */
export default function EventPane({ paneRef, onPaneScroll, scale, ticks, head, columns, children }: Props) {
  return (
    <div className="timeline overview overview-event-pane" style={{ "--timeline-head": `${head}px` } as CSSProperties}>
      <div className="timeline-scroll" ref={paneRef} onScroll={onPaneScroll}>
        <div className="timeline-head" style={{ gridTemplateColumns: columns.map((c) => `${c.width}px`).join(" ") }}>
          {columns.map((c) => (
            <div key={c.label} className="timeline-label">
              {c.label}
            </div>
          ))}
        </div>
        <div className="timeline-body">
          <TimelineLines scale={scale} ticks={ticks} />
          {children}
        </div>
      </div>
    </div>
  );
}
