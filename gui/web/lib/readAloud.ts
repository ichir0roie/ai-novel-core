import { useCallback, useEffect, useRef, useState } from "react";
import { rubyParts } from "./ruby";

/** 本文の中でルビの付いた語の読み。ルビは初めに出た所にだけ付くので、あとに出る同じ語もこの読みで読む。
 * 一字の語は、ほかの語の一部にも当たるので覚えない */
function readings(text: string): Map<string, string> {
  return new Map(rubyParts(text).flatMap((part) => (part.ruby !== null && part.text.length > 1 ? [[part.text, part.ruby] as const] : [])));
}

const escaped = (word: string) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** 段落を、読み上げに渡す文に分ける。長い文を一度に渡すと、途中で黙るブラウザがある */
function sentences(line: string, words: Map<string, string>): string[] {
  const pattern = words.size > 0 ? new RegExp([...words.keys()].sort((a, b) => b.length - a.length).map(escaped).join("|"), "g") : null;
  const spoken = rubyParts(line)
    .map((part) => part.ruby ?? (pattern ? part.text.replace(pattern, (word) => words.get(word) ?? word) : part.text))
    .join("");
  return (spoken.match(/[^。！？!?]+[。！？!?」』]*/g) ?? []).filter((sentence) => /[\p{L}\p{N}]/u.test(sentence));
}

/** 本文をブラウザの読み上げで段落ごとに読む。`rate` を変えると、次の文からその速さで読む。`at` は今読んでいる段落(読んでいなければ null) */
export function useReadAloud(text: string, rate: number) {
  const [at, setAt] = useState<number | null>(null);
  const [failed, setFailed] = useState(false);
  // 止めた・読み直したあとに届く、前の読み上げの「終わった」を無視する
  const run = useRef(0);
  const latestRate = useRef(rate);
  useEffect(() => {
    latestRate.current = rate;
  }, [rate]);

  const stop = useCallback(() => {
    run.current++;
    window.speechSynthesis?.cancel();
    setAt(null);
  }, []);

  const play = useCallback(
    (from: number) => {
      const synth = window.speechSynthesis;
      setFailed(!synth);
      if (!synth) return;
      synth.cancel();
      const own = ++run.current;
      const words = readings(text);
      const queue = text.split("\n").flatMap((line, index) => (index < from ? [] : sentences(line, words).map((sentence) => ({ index, sentence }))));
      const next = () => {
        if (own !== run.current) return;
        const item = queue.shift();
        if (!item) return setAt(null);
        const utterance = new SpeechSynthesisUtterance(item.sentence);
        utterance.lang = "ja-JP";
        utterance.rate = latestRate.current;
        utterance.onend = next;
        utterance.onerror = (e) => {
          if (own !== run.current || e.error === "interrupted" || e.error === "canceled") return;
          setFailed(true);
          setAt(null);
        };
        setAt(item.index);
        synth.speak(utterance);
      };
      next();
    },
    [text],
  );

  // 本文が変わったら、古い文を読み続けない。画面を離れたときも止める
  useEffect(() => stop, [play, stop]);

  return { at, failed, play, stop };
}
