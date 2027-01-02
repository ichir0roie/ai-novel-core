"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import ChapterPicker from "@/components/ChapterPicker";
import PageHelp from "@/components/PageHelp";
import {
  checkTimeline,
  findRepeatedPhrases,
  listForeshadowings,
  type Foreshadowing,
  type RepeatedPhrase,
  type RepeatedPhrases,
  type TimedPlot,
  type TimelineConflicts,
} from "@/lib/api";
import { useDefaultChapter } from "@/lib/chapter";
import { useLatest } from "@/lib/latest";
import { PageTitle } from "@/lib/meta";
import { useRefresh } from "@/lib/refresh";
import { T } from "@/lib/text";
import { useReplaceQuery } from "@/lib/timelinePage";

type View = "phrases" | "timeline" | "foreshadowing";
const VIEWS: View[] = ["phrases", "timeline", "foreshadowing"];

/** AI を使わずに章を機械的に見渡す画面。使いすぎの言い回しと、人物の時系列の食い違いと、回収していない伏線を並べ、行へのリンクを付ける */
export default function ChecksPage() {
  const search = useSearchParams();
  const storyId = Number(search.get("story_id")) || null;
  const view = VIEWS.find((each) => each === search.get("view")) ?? "phrases";
  const navigate = useReplaceQuery("/checks");
  const [phrases, setPhrases] = useState<RepeatedPhrases | null>(null);
  const [conflicts, setConflicts] = useState<TimelineConflicts | null>(null);
  const [foreshadowings, setForeshadowings] = useState<Foreshadowing[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useDefaultChapter(
    storyId,
    useCallback((id: number) => navigate({ story_id: id }), [navigate]),
    { required: true },
  );

  const startLoad = useLatest();
  const load = useCallback(async () => {
    if (storyId === null) return;
    const isLatest = startLoad();
    try {
      if (view === "phrases") {
        const result = await findRepeatedPhrases(storyId);
        if (isLatest()) setPhrases(result);
      } else if (view === "timeline") {
        const result = await checkTimeline(storyId);
        if (isLatest()) setConflicts(result);
      } else {
        const result = await listForeshadowings(storyId);
        if (isLatest()) setForeshadowings(result);
      }
      if (isLatest()) setError(null);
    } catch (e) {
      if (isLatest()) setError(e instanceof Error ? e.message : String(e));
    }
  }, [storyId, view, startLoad]);

  useEffect(() => {
    setPhrases(null);
    setConflicts(null);
    setForeshadowings(null);
    setError(null);
    void load();
  }, [load]);

  useRefresh(storyId === null ? null : load);

  const loaded = { phrases, timeline: conflicts, foreshadowing: foreshadowings }[view] !== null;
  return (
    <>
      <PageTitle kind={T.checks.title} />
      <div className="toolbar">
        <h1 style={{ margin: 0 }}>{T.checks.title}</h1>
        <PageHelp page={T.checks.title} help={T.help.checks} />
        <ChapterPicker value={storyId} onChange={(id) => id !== null && navigate({ story_id: id })} />
        <span className="segmented" role="group">
          {VIEWS.map((each) => (
            <button key={each} type="button" aria-pressed={view === each} onClick={() => navigate({ view: each })}>
              {T.checks.view[each]}
            </button>
          ))}
        </span>
      </div>
      {error && <div className="status error">{error}</div>}
      {storyId === null && <div className="status info">{T.checks.pickChapter}</div>}
      {storyId !== null && !loaded && !error && <div className="status info">{T.loading}</div>}
      {view === "phrases" && phrases && <Phrases data={phrases} />}
      {view === "timeline" && conflicts && <Timeline data={conflicts} />}
      {view === "foreshadowing" && foreshadowings && storyId !== null && <Foreshadowings rows={foreshadowings} storyId={storyId} />}
    </>
  );
}

function Phrases({ data }: { data: RepeatedPhrases }) {
  return (
    <div className="checks">
      <p className="hint">{T.checks.phrasesIntro(data.phrases.length, data.episode_count)}</p>
      {data.phrases.map((phrase) => (
        <details key={phrase.phrase} className="check-phrase">
          <summary>
            <span className="check-phrase-text">{phrase.phrase}</span>
            <span className="check-phrase-bar" aria-hidden="true">
              <span style={{ width: `${(phrase.episode_count / data.episode_count) * 100}%` }} />
            </span>
            <span className="check-phrase-count">{T.checks.uses(phrase.count, phrase.episode_count)}</span>
          </summary>
          <ul>
            {phrase.uses.map((use) => (
              <li key={use.episode_id}>
                <Link href={`/tables/episode/${use.episode_id}`}>{T.nameId(use.title, use.episode_id)}</Link>
                {use.count > 1 && <span className="hint"> ×{use.count}</span>}
                <div className="check-excerpt"><Excerpt text={use.excerpt} phrase={phrase} /></div>
              </li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}

function Excerpt({ text, phrase }: { text: string; phrase: RepeatedPhrase }) {
  const at = text.indexOf(phrase.phrase);
  if (at < 0) return text;
  return (
    <>
      …{text.slice(0, at)}
      <mark>{phrase.phrase}</mark>
      {text.slice(at + phrase.phrase.length)}…
    </>
  );
}

function Foreshadowings({ rows, storyId }: { rows: Foreshadowing[]; storyId: number }) {
  return (
    <div className="checks">
      <p className="hint">
        {T.checks.foreshadowingIntro(rows.filter((row) => row.state !== "paid_off").length, rows.length)}{" "}
        <Link href={`/tables/foreshadowing/new?story_id=${storyId}`}>{T.checks.addForeshadowing}</Link>
      </p>
      <ul className="check-list">
        {rows.map((row) => (
          <li key={row.id}>
            <span className={`check-state ${row.state}`}>{T.checks.state[row.state]}</span>{" "}
            <Link href={`/tables/foreshadowing/${row.id}`}>{T.nameId(row.name, row.id)}</Link>
            {row.text && <div className="check-excerpt">{row.text}</div>}
            <div>{T.checks.planted} {row.planted ? <PlotLink plot={row.planted} /> : T.none}</div>
            <div>{T.checks.payoff} {row.payoff ? <PlotLink plot={row.payoff} /> : T.none}</div>
          </li>
        ))}
      </ul>
    </div>
  );
}

function PlotLink({ plot }: { plot: Omit<TimedPlot, "start" | "end" | "location_id"> & { start: string | null; end?: string | null } }) {
  const href = plot.episode_id === null ? `/tables/plot/${plot.id}` : `/tables/episode/${plot.episode_id}`;
  return (
    <>
      <Link href={href}>{plot.episode_id === null ? T.checks.plot(plot.name, plot.id) : T.checks.episode(plot.name, plot.episode_id)}</Link>{" "}
      <span className="hint">{plot.end ? T.span(plot.start, plot.end) : plot.start}</span>
    </>
  );
}

function Timeline({ data }: { data: TimelineConflicts }) {
  return (
    <div className="checks">
      <p className="hint">{T.checks.timelineIntro}</p>
      <h2>{T.checks.lifespan(data.lifespan.length)}</h2>
      <ul className="check-list">
        {data.lifespan.map(({ character, birth, death, plot }) => (
          <li key={`${character.id}-${plot.id}`}>
            <Link href={`/tables/character/${character.id}`}>{T.nameId(character.name, character.id)}</Link>{" "}
            <span className="hint">{T.checks.lived(T.span(birth, death))}</span>
            <div><PlotLink plot={plot} /></div>
          </li>
        ))}
      </ul>
      <h2>{T.checks.overlaps(data.overlaps.length)}</h2>
      <ul className="check-list">
        {data.overlaps.map(({ first, second, same_location, characters }) => (
          <li key={`${first.id}-${second.id}`}>
            <div><PlotLink plot={first} /></div>
            <div><PlotLink plot={second} /></div>
            <span className={same_location ? "hint" : "check-warn"}>{same_location ? T.checks.samePlace : T.checks.otherPlace}</span>{" "}
            {characters.map((character, i) => (
              <span key={character.id}>
                {i > 0 && ", "}
                <Link href={`/tables/character/${character.id}`}>{character.name}</Link>
              </span>
            ))}
          </li>
        ))}
      </ul>
    </div>
  );
}
