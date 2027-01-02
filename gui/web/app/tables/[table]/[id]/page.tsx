"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import InstructionModal from "@/components/InstructionModal";
import KnowledgeModal from "@/components/KnowledgeModal";
import RecordForm from "@/components/RecordForm";
import UpperPlots, { PlotCard } from "@/components/UpperPlots";
import { invalidateOptions, prefetchOptions } from "@/components/ReferenceSelect";
import Related from "@/components/Related";
import NarouReactionsModal from "@/components/NarouReactionsModal";
import TextHistoryModal from "@/components/TextHistoryModal";
import StoryEpisodes, { type EpisodeLink } from "@/components/StoryEpisodes";
import {
  deleteCharacterMotivation,
  deleteCharacterSkill,
  deleteEpisode,
  deleteForeshadowing,
  deleteIdeaDetachingChildren,
  diff,
  getRecord,
  listAllRecords,
  saveStoryEpub,
  updateRecord,
  type EpisodeNeighbors,
  type PlotNeighbors,
  type Rec,
  type RecordResponse,
} from "@/lib/api";
import { PageTitle, referencedTables, tableMeta } from "@/lib/meta";
import { inNewTab, useOpenPage, type OpenModifiers } from "@/lib/openPage";
import { openPlotEpisode } from "@/lib/plotEpisode";
import { useRefresh } from "@/lib/refresh";
import { useSaveShortcut } from "@/lib/saving";
import { CalendarProvider, useRowScope } from "@/lib/scope";
import { stampOrder } from "@/lib/stamp";
import PageHelp from "@/components/PageHelp";
import { T } from "@/lib/text";
import { confirmLeave, useUnsaved } from "@/lib/unsaved";

/** start が空の行を最後に並べる子リスト。人物・関係・スキルの来歴の空の start は「年未定」(`db/schema.py` の CharacterHistory.start)。
 * ほかの子リストの空の start は「初めから」なので先頭に置く。 */
const UNDATED_LAST: Record<string, string[]> = {
  character: ["histories"], character_relation: ["histories"], character_skill: ["histories"],
};

/** 期間ごとの行(各要素が start を持つ子リスト)を、その画面のためだけに start 昇順で並べ直す。 */
function sortChildListsByStart(table: string, record: Rec): Rec {
  const sorted: Rec = { ...record };
  for (const [key, rows] of Object.entries(record)) {
    if (Array.isArray(rows) && rows.length > 0 && rows.every((row) => row && typeof row === "object" && "start" in row)) {
      const undatedLast = UNDATED_LAST[table]?.includes(key) ?? false;
      const order = (row: Rec) => {
        const at = stampOrder(row.start);
        return undatedLast && at === -Infinity ? Infinity : at;
      };
      sorted[key] = [...rows].sort((a, b) => {
        const x = order(a as Rec);
        const y = order(b as Rec);
        return x === y ? 0 : x < y ? -1 : 1;
      });
    }
  }
  return sorted;
}

/** 話の欄のうち、プロットが持つもの・プロットに揃うもの。フォームには並べず、時刻・場所・人物は閲覧専用のプロットのカード(`PlotCard`)に出す */
const EPISODE_PLOT_KEYS = ["title", "start", "end", "story_id", "custom_stamp_id", "location_id", "plot_id", "plot_text"];

/** 記録のページから戻る一覧。話は同じ作品で、スキル・モチベーションは同じ人物で絞った一覧に戻す。 */
function listHref(table: string, record: Rec): string {
  if (table === "episode" && record.story_id != null) return `/tables/${table}?story_id=${record.story_id}`;
  if ((table === "character_skill" || table === "character_motivation") && record.character_id != null)
    return `/tables/${table}?character_id=${record.character_id}`;
  return `/tables/${table}`;
}

export default function RecordPage() {
  const router = useRouter();
  const openPage = useOpenPage();
  const { table, id } = useParams<{ table: string; id: string }>();
  const meta = tableMeta(table);
  const [loaded, setLoaded] = useState<RecordResponse | null>(null);
  const [value, setValue] = useState<Rec>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [organizing, setOrganizing] = useState(false);
  const [instructing, setInstructing] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [reactions, setReactions] = useState(false);
  // 置き換えた前の文を残す欄(`episode_text_history`・`plot_text_history`)
  const historyKey = table === "episode" ? "main_text" : table === "plot" ? "text" : null;
  // 作品・話の AI への指示は、ふだんは欄に出さず、ボタンからモーダルで直す
  const hasInstruction = table === "story" || table === "episode";
  // 行の時刻は、行の作品の暦で出し入れする。暦が読めるまで欄を出さない(ピッカーが西暦で開かないように)
  const scope = useRowScope(table, id);

  const load = useCallback(async () => {
    setError(null);
    // 選択欄の選択肢を行と同じときに読み始め、行と一緒に `/api/batch` の一回で受ける
    const meta = tableMeta(table);
    if (meta) prefetchOptions(referencedTables(meta));
    try {
      const result = await getRecord(table, id);
      const record = sortChildListsByStart(table, result.record);
      setLoaded({ ...result, record });
      setValue(record);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [table, id]);

  useEffect(() => {
    void load();
  }, [load]);

  // 前後の話・プロットは行と一緒に返る(保存の返事にも、直した時刻・作品での並びが入る)
  const neighbors = (loaded?.related?.neighbors as EpisodeNeighbors | PlotNeighbors | undefined) ?? null;
  const step = neighbors && (table === "episode" || table === "plot")
    ? ([
        [neighbors.previous, T.record.previous, table === "episode" ? T.record.noPreviousEpisode : T.record.noPreviousPlot],
        [neighbors.next, T.record.next, table === "episode" ? T.record.noNextEpisode : T.record.noNextPlot],
      ] as const).map(([row, label, none]) => {
        const name = row && ("title" in row ? row.title : row.name);
        return { row, label, none, name };
      })
    : null;

  const changes = loaded ? diff(loaded.record, value) : {};
  const dirty = Object.keys(changes).length > 0;
  useUnsaved(Object.keys(changes));

  /** 保存できたら true。only を渡すとその欄の変更だけを送り、ほかの欄の変更は画面に残す */
  const save = (thenBack: boolean, only?: string[]): Promise<boolean> =>
    send(only ? Object.fromEntries(Object.entries(changes).filter(([key]) => only.includes(key))) : changes, thenBack);

  /** sending の欄だけを送る。送らない欄の変更は画面に残す。送るものが無ければ何もせず true */
  const send = async (sending: Rec, thenBack: boolean): Promise<boolean> => {
    if (Object.keys(sending).length === 0) return true;
    const kept = Object.fromEntries(Object.entries(changes).filter(([key]) => !(key in sending)));
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const result = await updateRecord(table, id, sending);
      const record = sortChildListsByStart(table, result.record);
      setLoaded({ ...result, record });
      setValue({ ...record, ...kept });
      invalidateOptions(table);
      setSaved(T.record.saved(Object.keys(sending)));
      if (thenBack) router.push(listHref(table, record));
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      return false;
    } finally {
      setBusy(false);
    }
  };

  /** 画面の変更を捨て、db の今の行を読み直す。ほかの人・AI の段が直した分も入る */
  const revert = async () => {
    setBusy(true);
    setSaved(null);
    try {
      await load();
    } finally {
      setBusy(false);
    }
  };

  // 読み直しは読み終えるまで待つので、読み終えたときの行・書きかけ・保存中かを ref で読む
  const latest = useRef({ loaded, value, busy });
  useEffect(() => {
    latest.current = { loaded, value, busy };
  });

  /** db の今の行を読み直す。`discard` の欄の書きかけは、捨ててよいかを尋ねてから捨てて db の中身にする。ほかの欄の書きかけは残す */
  const refresh = async (discard: string[]): Promise<void> => {
    if (latest.current.busy) return;
    const discarding = Object.keys(changes).filter((key) => discard.includes(key));
    if (discarding.length > 0 && !window.confirm(T.refresh.discard(discarding))) return;
    try {
      const result = await getRecord(table, id);
      const record = sortChildListsByStart(table, result.record);
      // 読んでいる間に打った分も残すよう、書きかけは読み終えてから数える
      const { loaded: before, value: current, busy: saving } = latest.current;
      if (!before || saving) return;
      const kept = Object.fromEntries(Object.entries(diff(before.record, current)).filter(([key]) => !discard.includes(key)));
      setLoaded({ ...result, record });
      setValue({ ...record, ...kept });
      setError(null);
      setSaved(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  // 画面の更新ボタンは、書きかけを全部捨てて読み直す(読めていなければ読み直すだけ)
  useRefresh(() => (loaded ? refresh(Object.keys(changes)) : load()));

  useSaveShortcut(() => void save(false), loaded !== null && !busy);

  /**
   * プロットの話のページへ移る。読んである話は古いことがあるので db を読み直し、話があればそれを開き、無ければ作ってから開く
   * (題・時刻はプロットのもの)。別タブで開いたときは、開いた話をこのページに映す(書きかけと食い違わないよう、読んである行と編集中の値の両方に入れる)
   */
  const goToEpisode = async (e: OpenModifiers) => {
    if (!inNewTab(e) && !confirmLeave()) return;
    setBusy(true);
    setError(null);
    setSaved(null);
    try {
      const episode = await openPlotEpisode(Number(id), e, (href) => router.push(href));
      if (episode.created) invalidateOptions("episode");
      if (!inNewTab(e)) return;
      setLoaded((p) => (p ? { ...p, record: { ...p.record, episode_id: episode.id } } : p));
      setValue((p) => ({ ...p, episode_id: episode.id }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
    setBusy(false);
  };

  const [exporting, setExporting] = useState(false);
  const exportEpub = async () => {
    if (!loaded) return;
    setBusy(true);
    setExporting(true);
    setError(null);
    try {
      await saveStoryEpub(id, loaded.label);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
      setExporting(false);
    }
  };

  const remove = async () => {
    if (!loaded) return;
    const label = T.nameId(loaded.label, id);
    setError(null);
    setSaved(null);
    let childIds: number[] = [];
    if (table === "idea") {
      try {
        childIds = (await listAllRecords("idea", { parent_idea_id: id })).map((child) => Number(child.id));
      } catch (e) {
        setError(T.record.deleteFailed(e instanceof Error ? e.message : String(e)));
        return;
      }
    }
    const message =
      table === "episode"
        ? T.record.confirmDeleteEpisode(label)
        : table === "character_skill"
          ? T.record.confirmDeleteSkill(label)
          : table === "character_motivation"
            ? T.record.confirmDeleteMotivation(label)
            : table === "foreshadowing"
              ? T.record.confirmDeleteForeshadowing(label)
              : T.record.confirmDeleteIdea(label, childIds.length);
    if (!window.confirm(message)) return;
    setBusy(true);
    try {
      if (table === "episode") await deleteEpisode(Number(id));
      else if (table === "character_skill") await deleteCharacterSkill(Number(id));
      else if (table === "character_motivation") await deleteCharacterMotivation(Number(id));
      else if (table === "foreshadowing") await deleteForeshadowing(Number(id));
      else await deleteIdeaDetachingChildren(Number(id), childIds);
      invalidateOptions(table);
      router.push(listHref(table, loaded.record));
    } catch (e) {
      setError(T.record.deleteFailed(e instanceof Error ? e.message : String(e)));
      setBusy(false);
    }
  };

  if (!meta) return <div className="status info">{T.loading}</div>;

  const content = (
    <div className="page-fill">
      <PageTitle kind={meta.name} record={loaded && T.nameId(loaded.label, id)} />
      {!loaded && error && <div className="status error">{error}</div>}
      {loaded && scope && (
        <div className="panel fill">
          <RecordForm
            meta={meta}
            value={value}
            onChange={setValue}
            mode="edit"
          titleHelp={<PageHelp page={meta.name} help={T.help.record} extra={T.help.tables[table] ? [T.help.tables[table]] : []} />}
            hidden={[...(hasInstruction ? ["instruction"] : []), ...(table === "episode" ? EPISODE_PLOT_KEYS : [])]}
            onSave={() => void save(false)}
            onRefresh={refresh}
            sectionLabel={table === "episode" ? T.nameId(value.title, id) : table === "plot" ? T.nameId(value.name, id) : undefined}
            titleNote={
              <>
                <span className="doc-ref">
                  <Link href={listHref(table, loaded.record)}>{meta.name}</Link> / <span className="doc-id">{T.idMark(id)}</span>
                </span>
                {step && (
                  <span className="episode-step">
                    {step.map(({ row, label, none, name }) => (
                      <button
                        key={label}
                        className="ghost"
                        disabled={!row}
                        title={row ? `${T.nameId(name, row.id)}${row.start ? ` — ${row.start}` : ""}` : none}
                        onClick={(e) => row && openPage(`/tables/${table}/${row.id}`, e)}
                      >
                        {label}
                      </button>
                    ))}
                  </span>
                )}
              </>
            }
            header={
              <>
                {error && <div className="status error">{error}</div>}
                {saved && !error && <div className="status ok">{saved}</div>}
              </>
            }
            side={
              <>
                <Related related={loaded.related ?? {}} owner={{ table, id, label: T.nameId(loaded.label, id) }} />
                {table === "episode" && loaded.record.plot_id != null && (
                  // 話の題・時刻・場所・登場人物は話のプロットのもの。直すのはプロットの画面(カードの Open plot)
                  <div className="plot-cards">
                    <PlotCard
                      plot={{
                        id: loaded.record.plot_id,
                        name: loaded.record.title,
                        start: loaded.record.start,
                        end: loaded.record.end,
                        location_id: loaded.record.location_id,
                        character_ids: loaded.record.character_ids,
                        mentioned_character_ids: loaded.record.mentioned_character_ids,
                        story_id: loaded.record.story_id,
                        text: loaded.record.plot_text,
                      }}
                      label={T.upperPlot.own}
                      showStory={false}
                      at={loaded.record.start}
                      labels={loaded.labels}
                    />
                  </div>
                )}
                {table === "plot" && (
                  <UpperPlots
                    plots={(loaded.related?.upper_plots as Rec[] | undefined) ?? []}
                    storyId={loaded.record.story_id}
                    at={loaded.record.start}
                  />
                )}
              </>
            }
            aside={
              table === "story" ? (
                <StoryEpisodes storyId={id} links={(loaded.related?.episodes as EpisodeLink[] | undefined) ?? []} />
              ) : undefined
            }
            tools={
              <>
                {hasInstruction && (
                  <button className="ghost" onClick={() => setInstructing(true)} disabled={busy}>
                    {T.instruction.open(((loaded.record.instruction as string | null) ?? "").length)}
                  </button>
                )}
                {table === "story" && (
                  <button className="ghost" onClick={() => void exportEpub()} disabled={busy} title={T.epub.hint}>
                    {exporting ? T.epub.making : T.epub.button}
                  </button>
                )}
                {table === "story" && loaded.record.narou_novel_id != null && (
                  <button className="ghost" onClick={() => setReactions(true)} title={T.narou.hint}>
                    {T.narou.button}
                  </button>
                )}
                {historyKey && (
                  <button className="ghost" onClick={() => setComparing(true)} disabled={busy}>
                    {T.textHistory.open}
                  </button>
                )}
                {table === "plot" && (
                  // 話はプロットの名前・時刻を題・時刻にするので、話をまだ作っていなければ書きかけを保存してから作る。話とプロットは一対一
                  <button
                    className="ghost"
                    onClick={(e) => void goToEpisode(e)}
                    disabled={busy || (loaded.record.episode_id == null && dirty)}
                    title={loaded.record.episode_id == null && dirty ? T.plotEpisode.saveFirst : undefined}
                  >
                    {loaded.record.episode_id == null ? T.plotEpisode.create : T.plotEpisode.open}
                  </button>
                )}
                {table === "character" && (
                  // 自分の芯・来歴の知る相手も直すので、画面の編集中の値と食い違わないよう保存してから開く
                  <button className="ghost" onClick={() => setOrganizing(true)} disabled={busy || dirty}
                    title={dirty ? T.knowledge.openDisabled : undefined}>
                    {T.knowledge.open}
                  </button>
                )}
                {(table === "episode" || table === "idea" || table === "character_skill" ||
                  table === "character_motivation" || table === "foreshadowing") && (
                  <details className="doc-more">
                    <summary className="ghost" title={T.record.more} aria-label={T.record.more}>•••</summary>
                    <div className="doc-more-menu">
                      <button className="danger" onClick={() => void remove()} disabled={busy}>
                        {T.record.delete}
                      </button>
                    </div>
                  </details>
                )}
              </>
            }
            actions={
              dirty || busy ? (
                <div className="actionbar">
                  <div className="inner">
                    <span className="meta">{T.record.unsaved(Object.keys(changes))}</span>
                    <span className="spacer" />
                    <button onClick={() => void revert()} disabled={busy}>
                      {T.record.revert}
                    </button>
                    <button onClick={() => save(true)} disabled={busy || !dirty}>
                      {T.record.saveAndBack}
                    </button>
                    <button className="primary" onClick={() => save(false)} disabled={busy || !dirty}>
                      {T.record.save}
                    </button>
                  </div>
                </div>
              ) : undefined
            }
          />
          {instructing && (
            <InstructionModal
              note={table === "story" ? T.instruction.note.story : T.instruction.note.episode}
              value={(loaded.record.instruction as string | null) ?? ""}
              error={error}
              onClose={() => setInstructing(false)}
              onSave={(text) => send({ instruction: text }, false)}
            />
          )}
          {reactions && loaded.record.narou_novel_id != null && (
            <NarouReactionsModal novel={Number(loaded.record.narou_novel_id)} onClose={() => setReactions(false)} />
          )}
          {comparing && historyKey && (
            <TextHistoryModal
              table={table === "episode" ? "episode" : "plot"}
              id={Number(id)}
              title={T.textHistory.title(T.nameId(loaded.label, id))}
              value={(value[historyKey] as string | null) ?? ""}
              onChange={(text) => setValue((p) => ({ ...p, [historyKey]: text }))}
              onClose={() => setComparing(false)}
            />
          )}
          {organizing && (
            <KnowledgeModal
              characterId={Number(id)}
              characterName={T.nameId(loaded.label, id)}
              onClose={() => setOrganizing(false)}
              onSaved={() => void load()}
            />
          )}
        </div>
      )}
    </div>
  );
  return (
    <CalendarProvider calendar={scope?.calendar ?? null}>{content}</CalendarProvider>
  );
}
