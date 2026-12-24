"use client";

import { useRef, useState } from "react";
import { flushSync } from "react-dom";
import { readRubiedText, type RubiedText } from "@/lib/api";
import { RUBY_MARKS, rubyMark, withoutRuby } from "@/lib/ruby";
import { T } from "@/lib/text";
import { AutoGrowTextarea } from "./FieldInput";
import OpenableText from "./OpenableText";
import RubyText from "./RubyText";

type Props = {
  episodeId: number;
  value: string;
  onChange: (value: string) => void;
  title: string;
  label?: string;
  onSave?: () => void;
  onRefresh?: () => Promise<void>;
};

/** textarea の [start, end) を text に置き換える。ブラウザの取り消し(Ctrl+Z)で戻せるよう、打ったのと同じ口で入れる。
 * 入れた所へ画面が飛ばないよう、読んでいた位置に戻す。 */
function replaceRange(area: HTMLTextAreaElement, start: number, end: number, text: string): boolean {
  const { scrollX, scrollY } = window;
  area.focus({ preventScroll: true });
  area.setSelectionRange(start, end);
  const done = document.execCommand("insertText", false, text);
  window.scrollTo(scrollX, scrollY);
  return done;
}

/** 話の本文の欄。地の文なのでマークダウンにせずそのまま書き、ルビを付けるボタンと、ルビを付けた形で読む切り替えを上に置く。
 * どのボタンも欄の文を変えるだけで、保存は Save で行う。 */
export default function EpisodeText({ episodeId, value, onChange, title, label, onSave, onRefresh }: Props) {
  const box = useRef<HTMLDivElement>(null);
  const [reading, setReading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; error: boolean } | null>(null);
  const fail = (e: unknown) => setNote({ text: e instanceof Error ? e.message : String(e), error: true });
  const wordsOf = (words: RubiedText["added"]) => words.map((word) => `${word.name}(${word.reading})`);

  /** 選んだ語にルビを付ける。db に読みのある名前なら、その読みを初めから入れて尋ねる */
  const addToSelection = async () => {
    const area = box.current?.querySelector("textarea");
    if (!area) return;
    const { selectionStart: start, selectionEnd: end } = area;
    const word = area.value.slice(start, end);
    if (!word.trim() || RUBY_MARKS.test(word)) return setNote({ text: T.ruby.selectFirst, error: false });
    setNote(null);
    let known = "";
    try {
      const { added } = await readRubiedText(episodeId, word);
      if (added.length === 1 && added[0].name === word) known = added[0].reading;
    } catch {
      // 読みを引けなくても、手で入れられる
    }
    const ruby = window.prompt(T.ruby.ask(word), known)?.trim();
    if (!ruby || RUBY_MARKS.test(ruby)) return;
    // 読みを引くあいだに文が変わっていたら、違う所に入れない
    if (area.value.slice(start, end) !== word) return setNote({ text: T.ruby.selectFirst, error: false });
    const mark = rubyMark(word, ruby);
    if (!replaceRange(area, start, end, mark)) onChange(area.value.slice(0, start) + mark + area.value.slice(end));
  };

  const addFromReadings = async () => {
    setNote(null);
    setBusy(true);
    try {
      const { text, added, conflicts } = await readRubiedText(episodeId, value);
      const area = box.current?.querySelector("textarea");
      // 欄が disabled のままでは打ち込めないので、先に描き直す
      flushSync(() => setBusy(false));
      if (added.length > 0 && !(area && replaceRange(area, 0, area.value.length, text))) onChange(text);
      setNote({
        text: [
          added.length > 0 ? T.ruby.added(wordsOf(added)) : conflicts.length === 0 ? T.ruby.nothing : "",
          conflicts.length > 0 ? T.ruby.conflicts(conflicts.map((one) => `${one.name}(${one.readings.join(" / ")})`)) : "",
        ]
          .filter(Boolean)
          .join(" "),
        error: false,
      });
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <OpenableText
      title={title}
      label={label}
      value={value}
      onChange={onChange}
      onSave={onSave}
      onRefresh={onRefresh}
      preview={(text) => <RubyText text={text} />}
      letters={withoutRuby(value).length}
    >
      <div ref={box}>
        <div className="episode-text-tools">
          <button type="button" aria-pressed={reading} title={reading ? T.ruby.writeHint : T.ruby.readHint} onClick={() => setReading(!reading)}>
            {reading ? T.ruby.write : T.ruby.read}
          </button>
          {!reading && (
            <>
              {/* 押しても textarea の選んだ所が消えないよう、フォーカスを移さない */}
              <button type="button" disabled={busy} title={T.ruby.addHint} onMouseDown={(e) => e.preventDefault()} onClick={() => void addToSelection()}>
                {T.ruby.add}
              </button>
              <button type="button" disabled={busy || value.trim() === ""} title={T.ruby.addAllHint} onClick={() => void addFromReadings()}>
                {T.ruby.addAll}
              </button>
            </>
          )}
          {note && <span className={note.error ? "status error" : "hint"} role="status">{note.text}</span>}
        </div>
        {reading ? (
          <div className="section markdown-preview auto episode-text-read">
            <RubyText text={value} />
          </div>
        ) : (
          // busy のあいだに打つと、返った文で上書きしてしまう
          <fieldset disabled={busy} style={{ display: "contents" }}>
            <AutoGrowTextarea className="section" value={value} onChange={onChange} />
          </fieldset>
        )}
      </div>
    </OpenableText>
  );
}
