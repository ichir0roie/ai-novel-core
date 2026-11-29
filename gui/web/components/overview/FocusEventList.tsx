"use client";

import { useEffect, useState } from "react";
import type { OverviewEvent } from "@/lib/api";
import type { OpenModifiers } from "@/lib/openPage";
import { pad2, parseStamp } from "@/lib/stamp";
import { T } from "@/lib/text";

// 出来事ごとに開き閉じを覚える所({出来事の id: 開いているか})。覚えていない出来事は、AI の出来事を閉じ、ほかを開く
const OPEN_STORAGE_KEY = "overview-focus-open";

type OpenState = Record<number, boolean>;

/** 覚えてある開き閉じ。読めない・形の違う値は捨てる */
function savedOpen(): OpenState {
  try {
    const saved = JSON.parse(localStorage.getItem(OPEN_STORAGE_KEY) ?? "null");
    if (!saved || typeof saved !== "object") return {};
    return Object.fromEntries(
      Object.entries(saved).filter(([id, open]) => Number.isInteger(Number(id)) && typeof open === "boolean"),
    ) as OpenState;
  } catch {
    return {};
  }
}

/** 押して変えた開き閉じを、この端末に覚えて読み戻す */
function useOpenState() {
  const [state, setState] = useState<OpenState>({});
  useEffect(() => setState(savedOpen()), []);
  const isOpen = (event: OverviewEvent) => state[event.id] ?? event.origin !== "ai";
  /** 開き閉じを変える。既定の開き方に戻ったら覚えから外す */
  const toggle = (event: OverviewEvent) => {
    const next = { ...state };
    const open = !isOpen(event);
    if (open === (event.origin !== "ai")) delete next[event.id];
    else next[event.id] = open;
    setState(next);
    try {
      localStorage.setItem(OPEN_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // 覚えられなくても、この画面の中では効く
    }
  };
  return { isOpen, toggle };
}

/** 一覧に出す時刻。始まりは月/日と時・分、同じ日に終わるなら終わりは時・分だけ、日をまたぐなら月/日を添える */
function clockSpan(start: string, end: string | null): string {
  const s = parseStamp(start);
  if (!s) return start;
  const clock = (p: { hour: number; minute: number }) => `${pad2(p.hour)}:${pad2(p.minute)}`;
  const date = (p: { month: number; day: number }) => `${pad2(p.month)}/${pad2(p.day)}`;
  const e = parseStamp(end);
  if (!e) return `${date(s)} ${clock(s)}`;
  const sameDay = e.year === s.year && e.month === s.month && e.day === s.day;
  return `${date(s)} ${clock(s)} – ${sameDay ? "" : `${date(e)} `}${clock(e)}`;
}

type ListProps = {
  events: OverviewEvent[];
  selectedId: number | null;
  /** 動かして、まだ保存していない出来事 */
  changedIds: { has: (id: number) => boolean };
  /** 押した出来事のページへ移る */
  onOpen: (event: OverviewEvent, e: OpenModifiers) => void;
  /** 出来事が無いときの案内 */
  empty?: string;
};

/**
 * 出来事を時刻・場所・名前・本文の順に縦に並べる一覧(フォーカスの右の一覧と、見取り図の画面より長い出来事の列)。
 * AI が足した出来事は灰色にし、名前だけを出す。押すと出来事のページへ移り、左端のボタンで本文の開き閉じを変えて覚える
 */
export function EventDigestList({ events, selectedId, changedIds, onOpen, empty }: ListProps) {
  const { isOpen, toggle } = useOpenState();
  return (
    <ol className="overview-focus-list">
      {events.length === 0 && empty && <li className="hint">{empty}</li>}
      {events.map((event) => {
        const open = isOpen(event);
        const label = open ? T.overview.collapseEvent : T.overview.expandEvent;
        return (
          <li
            key={event.id}
            className={[
              "overview-focus-event",
              event.origin === "ai" ? "ai" : "",
              open ? "" : "closed",
              selectedId === event.id ? "selected" : "",
              changedIds.has(event.id) ? "changed" : "",
            ].join(" ")}
            onClick={(e) => onOpen(event, e)}
          >
            <button
              type="button"
              className="ghost icon overview-focus-toggle"
              aria-expanded={open}
              aria-label={label}
              title={label}
              onClick={(e) => {
                e.stopPropagation();
                toggle(event);
              }}
            >
              <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true">
                <path
                  d={open ? "M6 9l6 6 6-6" : "M9 6l6 6-6 6"}
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            </button>
            <div className="overview-focus-body">
              {open && (
                <div className="overview-focus-meta">
                  {[clockSpan(event.start, event.end), event.location_name].filter(Boolean).join(" · ")}
                </div>
              )}
              <div className="overview-focus-name">
                <span className="overview-id">ev{event.id}</span>
                {event.name}
              </div>
              {open && event.text && <div className="overview-focus-text">{event.text}</div>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

type Props = Omit<ListProps, "empty"> & {
  /** 話の枠で開いた話の期間に絞っているか(見出しと、空のときの案内を変える) */
  inPeriod: boolean;
};

/** フォーカスの右の三分の一の、出来事の一覧。時間の軸とは別にスクロールする */
export default function FocusEventList({ inPeriod, ...list }: Props) {
  return (
    <aside className="overview-focus-pane">
      <div className="overview-focus-head">{inPeriod ? T.overview.focusEventsOn(list.events.length) : T.overview.events}</div>
      <EventDigestList {...list} empty={inPeriod ? T.overview.noEventsInPeriod : T.overview.noEventsOnScreen} />
    </aside>
  );
}
