"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { searchWorld, type WorldHit } from "@/lib/api";
import { useOpenPage, type OpenModifiers } from "@/lib/openPage";
import { T } from "@/lib/text";

export type Destination = { href: string; label: string };
/** 並べる一行。作品の中身から見つけた行は、表の名前と語の出た所の抜き書きを添える */
type Entry = Destination & { kind?: string; excerpt?: string };

const SEARCH_DELAY = 250;
// 抜き書きは一行に切って出すので、当たった語が見えるよう、語の前をこの字数まで縮める
const LEAD = 8;

/** 抜き書きの、当たった語の所に印を付ける */
function Excerpt({ text, words }: { text: string; words: string[] }) {
  const lower = text.toLowerCase();
  const word = words.find((each) => lower.includes(each.toLowerCase()));
  if (!word) return <span className="palette-excerpt">{text}</span>;
  const at = lower.indexOf(word.toLowerCase());
  return (
    <span className="palette-excerpt">
      {at > LEAD ? `…${text.slice(at - LEAD, at)}` : text.slice(0, at)}
      <mark>{text.slice(at, at + word.length)}</mark>
      {text.slice(at + word.length)}
    </span>
  );
}

type Props = {
  destinations: Destination[];
  onClose: () => void;
};

/** Ctrl+K(Mac は ⌘K)で開く、行き先の名前か、作品の中身(人物・場所・アイデア・プロット・出来事など)の語を打ち込んで飛ぶメニュー。↑↓ で選び Enter で飛ぶ(Ctrl+Enter・Ctrl+クリックは別タブ)。背景クリックか Escape で閉じる。 */
export default function CommandPalette({ destinations, onClose }: Props) {
  const openPage = useOpenPage();
  const [query, setQuery] = useState("");
  const [cursor, setCursor] = useState(0);
  const [found, setFound] = useState<{ query: string; hits: WorldHit[]; error?: string }>({ query: "", hits: [] });
  const listRef = useRef<HTMLUListElement>(null);
  const searched = query.trim();

  useEffect(() => {
    if (searched === "") return;
    let stale = false;
    const timer = setTimeout(() => {
      searchWorld([...new Set(searched.split(/\s+/))]).then(
        (hits) => !stale && setFound({ query: searched, hits }),
        (e) => !stale && setFound({ query: searched, hits: [], error: e instanceof Error ? e.message : String(e) }),
      );
    }, SEARCH_DELAY);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [searched]);
  const searching = searched !== "" && found.query !== searched;

  const pages = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    return destinations.filter((destination) => {
      const text = `${destination.label} ${destination.href}`.toLowerCase();
      return words.every((word) => text.includes(word));
    });
  }, [destinations, query]);
  const matches: Entry[] = [
    ...pages,
    ...(searched === "" || searching ? [] : found.hits).map((hit) => ({
      href: `/tables/${hit.table}/${hit.id}`,
      label: T.nameId(hit.label, hit.id),
      kind: hit.table,
      excerpt: hit.excerpts.find((excerpt) => excerpt !== hit.label),
    })),
  ];

  useEffect(() => setCursor(0), [query]);

  useEffect(() => {
    listRef.current?.children[cursor]?.scrollIntoView({ block: "nearest" });
  }, [cursor]);

  const go = (destination: Destination | undefined, e: OpenModifiers) => {
    if (!destination) return;
    onClose();
    openPage(destination.href, e);
  };

  return (
    <div className="palette-backdrop" onClick={onClose}>
      <div
        className="palette"
        role="dialog"
        aria-label={T.nav.search}
        onClick={(e) => e.stopPropagation()}
        onKeyDown={(e) => {
          if (e.nativeEvent.isComposing) return;
          if (e.key === "Escape") onClose();
          // 行は ↑↓ で選ぶ。Tab で窓の外へ出さない
          if (e.key === "Tab") e.preventDefault();
        }}
      >
        <input
          autoFocus
          value={query}
          placeholder={T.nav.search}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            // 変換の確定の Enter・候補を選ぶ矢印で飛ばない
            if (e.nativeEvent.isComposing) return;
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setCursor((value) => Math.min(value + 1, matches.length - 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setCursor((value) => Math.max(value - 1, 0));
            } else if (e.key === "Enter") {
              e.preventDefault();
              go(matches[cursor], e);
            }
          }}
        />
        <ul ref={listRef}>
          {matches.map((destination, index) => (
            <li key={destination.href} className={index === cursor ? "on" : ""}>
              <button type="button" tabIndex={-1} onMouseMove={() => setCursor(index)} onClick={(e) => go(destination, e)}>
                {destination.kind && <span className="palette-kind">{destination.kind}</span>}
                {destination.label}
                {destination.excerpt && <Excerpt text={destination.excerpt} words={searched.split(/\s+/)} />}
              </button>
            </li>
          ))}
          {searching && <li className="none">{T.nav.searching}</li>}
          {!searching && found.error && searched !== "" && <li className="none">{found.error}</li>}
          {!searching && matches.length === 0 && <li className="none">{T.nav.noMatch}</li>}
        </ul>
      </div>
    </div>
  );
}
