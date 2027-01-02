"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useReadAloud } from "@/lib/readAloud";
import { T } from "@/lib/text";
import RubyText from "./RubyText";

const VERTICAL_KEY = "reader-vertical";
const RATE_KEY = "reader-rate";
const RATES = [0.8, 1, 1.25, 1.5, 2];

function remember(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // 覚えられなくても、この画面の中では効く
  }
}

/** 画面全体に広げた本文を読む形。ルビを付け、縦書きへの切り替えと、ブラウザの音声での読み上げを持つ。
 * 読み上げ中は読んでいる段落に印を付け、段落を押すとそこから読む */
export default function EpisodeReader({ text }: { text: string }) {
  const [vertical, setVertical] = useState(false);
  const [rate, setRate] = useState(1);
  const { at, failed, play, stop } = useReadAloud(text, rate);
  const body = useRef<HTMLDivElement>(null);
  const lines = useMemo(() => text.split("\n"), [text]);

  useEffect(() => {
    try {
      setVertical(localStorage.getItem(VERTICAL_KEY) === "1");
      const saved = Number(localStorage.getItem(RATE_KEY));
      if (RATES.includes(saved)) setRate(saved);
    } catch {
      // 使えない localStorage は、横書き・ふつうの速さとして扱う
    }
  }, []);

  useEffect(() => {
    if (at !== null) body.current?.children[at]?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [at]);

  // 縦書きは横へ読み進むので、ホイールの縦の動きを横のスクロールにする。React の onWheel は passive で、既定の動きを止められない
  useEffect(() => {
    const box = body.current;
    if (!box || !vertical) return;
    const onWheel = (e: WheelEvent) => {
      if (e.ctrlKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
      e.preventDefault();
      box.scrollLeft -= e.deltaMode === WheelEvent.DOM_DELTA_LINE ? e.deltaY * 30 : e.deltaY;
    };
    box.addEventListener("wheel", onWheel, { passive: false });
    return () => box.removeEventListener("wheel", onWheel);
  }, [vertical]);

  return (
    <div className={`reader ${vertical ? "vertical" : ""}`}>
      <div className="reader-tools">
        <button
          type="button"
          aria-pressed={vertical}
          onClick={() => {
            setVertical(!vertical);
            remember(VERTICAL_KEY, vertical ? "0" : "1");
          }}
        >
          {T.reader.vertical}
        </button>
        <button type="button" aria-pressed={at !== null} title={T.reader.playHint} onClick={() => (at === null ? play(0) : stop())}>
          {at === null ? T.reader.play : T.reader.stop}
        </button>
        <label>
          {T.reader.rate}
          <select
            value={rate}
            onChange={(e) => {
              setRate(Number(e.target.value));
              remember(RATE_KEY, e.target.value);
            }}
          >
            {RATES.map((each) => (
              <option key={each} value={each}>
                ×{each}
              </option>
            ))}
          </select>
        </label>
        {failed && <span className="status error">{T.reader.failed}</span>}
      </div>
      <div
        ref={body}
        className={`reader-body ${at === null ? "" : "playing"}`}
        tabIndex={0}
        aria-label={T.reader.body}
        onKeyDown={(e) => {
          if (!vertical || (e.key !== "PageDown" && e.key !== "PageUp")) return;
          e.preventDefault();
          const page = e.currentTarget.clientWidth * 0.9;
          e.currentTarget.scrollLeft += e.key === "PageDown" ? -page : page;
        }}
      >
        {lines.map((line, index) => (
          <p key={index} className={index === at ? "speaking" : ""} onClick={at === null ? undefined : () => play(index)}>
            {line === "" ? <br /> : <RubyText text={line} />}
          </p>
        ))}
      </div>
    </div>
  );
}
