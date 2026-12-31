"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { deleteMemes, getRecord, labelOf, listRecords, listWhole, type RecordList } from "@/lib/api";
import { defaultChapter, sharesChapter } from "@/lib/chapter";
import { rememberSort, savedSort } from "@/lib/listSort";
import { NOT_CREATABLE, PageTitle, tableMeta } from "@/lib/meta";
import { inNewTab, openInNewTab, useOpenPage, type OpenModifiers } from "@/lib/openPage";
import { useRefresh } from "@/lib/refresh";
import StoryTree from "@/components/StoryTree";
import IdeaTree from "@/components/IdeaTree";
import CharacterTree from "@/components/CharacterTree";
import ChapterPicker from "@/components/ChapterPicker";
import StylePreferenceEditor from "@/components/StylePreferenceEditor";
import ListTable, { nextSort, Pager } from "@/components/ListTable";
import NameId from "@/components/NameId";
import PlotRecordPanel from "@/components/PlotRecordPanel";
import PageHelp from "@/components/PageHelp";
import { T, type Help } from "@/lib/text";

const PAGE = 50;
// 列名の query として扱わない(絞り込みのチップに出さない)もの
const RESERVED = new Set(["q", "limit", "offset", "sort", "order", "chapter"]);
// 一覧で選んでまとめて消せるテーブル。抜き出しで溜まるミームを、本文を見て間引く
const BULK_DELETE: Partial<Record<string, (ids: number[]) => Promise<unknown>>> = { meme: deleteMemes };
// 横の枠(`PlotPanel`)が全面に重なる幅(globals.css の .side-panel)。この幅までは、行を押すとプロットの画面へ移る
const NARROW = "(max-width: 900px)";

/** 横の枠を開けるだけの幅があるか。読むまでは狭いとみなす(押せばプロットの画面へ移る) */
function useWide(): boolean {
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const query = window.matchMedia(NARROW);
    const update = () => setWide(!query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return wide;
}

export default function TablePage() {
  const { table } = useParams<{ table: string }>();
  const router = useRouter();
  const openPage = useOpenPage();
  const search = useSearchParams();
  const meta = tableMeta(table);
  const [data, setData] = useState<RecordList | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState(search.get("q") ?? "");
  const storyId = table === "episode" ? search.get("story_id") : null;
  const [storyLabel, setStoryLabel] = useState<string | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [reload, setReload] = useState(0);
  const [deleting, setDeleting] = useState(false);
  const bulkDelete = BULK_DELETE[table];
  const creatable = !NOT_CREATABLE.has(table);
  // PC の幅のプロットの一覧は、押した行を見取り図と同じ右の枠で開く
  const wide = useWide();
  const [side, setSide] = useState<number | null>(null);
  const sideDirty = useRef(false);
  const onSideDirty = useCallback((dirty: boolean) => {
    sideDirty.current = dirty;
  }, []);
  const sidePanel = table === "plot" && wide;
  // 話の一覧を作品から開いたとき(story_id)は、見出しがその作品を出すので、章の欄は出さない
  const chapterFilter = !!meta?.chapter_filter && !storyId;
  const chapterId = chapterFilter ? Number(search.get("chapter")) || null : null;

  // 引数の無い URL(Menu など)で開いたら、画面で共有する章(全体を見る表は除く)と、この表で覚えた並びを URL に入れてから読む
  const restoring = search.toString() === "";
  useEffect(() => {
    if (!restoring || !meta) return;
    const p = savedSort(table);
    if (!p.has("sort")) p.set("sort", meta.sort);
    if (!p.has("order")) p.set("order", meta.order);
    const chapter = meta.chapter_filter && sharesChapter(table) ? defaultChapter() : null;
    if (chapter !== null) p.set("chapter", String(chapter));
    router.replace(`/tables/${table}?${p.toString()}`);
  }, [restoring, meta, table, router]);

  // 並びの既定はテーブルごと(TableMeta.sort / order)。meta が来るまでは決められない
  const params = useMemo(() => {
    if (!meta || restoring) return null;
    const p = new URLSearchParams(search.toString());
    if (!p.has("limit")) p.set("limit", String(PAGE));
    if (!p.has("sort")) p.set("sort", meta.sort);
    if (!p.has("order")) p.set("order", meta.order);
    return p;
  }, [search, meta, restoring]);
  // 章・参照の列で絞っているあいだは、ページに分けずに全部の行を出す
  const showAll = chapterId !== null || !!meta?.columns.some((c) => search.get(c.key));

  // 全部の行は読むのに時間が掛かるので、条件を変えたら、前の条件で読んだ結果は捨てる
  const latestLoad = useRef(0);
  const loadList = useCallback(async () => {
    if (!params) return;
    const load = ++latestLoad.current;
    try {
      const result = await (showAll ? listWhole : listRecords)(table, params);
      if (load !== latestLoad.current) return;
      setData(result);
      setError(null);
    } catch (e) {
      if (load === latestLoad.current) setError(e instanceof Error ? e.message : String(e));
    }
  }, [table, params, showAll]);

  useEffect(() => {
    setError(null);
    setSelected(new Set());
    void loadList();
  }, [loadList, reload]);

  useEffect(() => {
    if (!storyId) return;
    let alive = true;
    getRecord("story", storyId)
      .then((r) => alive && setStoryLabel(r.label))
      .catch(() => alive && setStoryLabel(null));
    return () => {
      alive = false;
    };
  }, [storyId]);

  // 木・書き方の画面は、それぞれの部品が自分の読み直しを付ける
  const hasTree = table === "story" || table === "idea" || table === "character";
  const tree = hasTree && (search.get("view") ?? "tree") === "tree";
  const styleEditor = table === "style_preference" && search.get("view") !== "list";
  useRefresh(meta && params && !tree && !styleEditor ? loadList : null);

  const recordName = storyId ? T.nameId(storyLabel, storyId) : null;
  const title = recordName ? T.list.episodesOf(recordName) : table;

  const setParams = (changes: Record<string, string | null>) => {
    const p = new URLSearchParams(search.toString());
    for (const [key, value] of Object.entries(changes)) {
      if (value === null || value === "") p.delete(key);
      else p.set(key, value);
    }
    if (!("offset" in changes)) p.delete("offset");
    router.push(`/tables/${table}?${p.toString()}`);
  };
  const setParam = (key: string, value: string | null) => setParams({ [key]: value });

  if (!meta || !params) return <div className="status info">{T.loading}</div>;
  const offset = Number(params.get("offset") ?? 0);
  const total = data?.total ?? 0;
  const sort = params.get("sort") ?? meta.sort;
  const order = params.get("order") === "asc" ? "asc" : "desc";

  // 作品(story)は場所の木、アイデア(idea)は parent_idea_id の木、人物(character)は居場所の木でツリー表示を持つ。
  // 既定はどれもツリー(`?view=list` で表)
  const tableHelp = T.help.tables[table];
  const heading = (text: string, help: Help) => (
    <div className="page-heading">
      <h1>{text}</h1>
      <PageHelp page={text} help={help} extra={tableHelp ? [tableHelp] : []} />
    </div>
  );
  const viewSwitch = hasTree && (
    <span className="segment">
      <button type="button" className={tree ? "on" : ""} onClick={() => setParam("view", "tree")}>
        {T.list.tree}
      </button>
      <button type="button" className={tree ? "" : "on"} onClick={() => setParam("view", "list")}>
        {T.list.list}
      </button>
    </span>
  );
  const chapterPicker = chapterFilter && (
    <ChapterPicker value={chapterId} share={sharesChapter(table)} onChange={(id) => setParam("chapter", id === null ? null : String(id))} />
  );
  if (tree) {
    // 章を変えたら、前の章で読んだ木が後から届いて重ならないよう作り直す(story は並べ替えの途中を捨てないよう作り直さず、読み直しもしない)
    return (
      <>
        <PageTitle kind={table} record={recordName} />
        {heading(table, T.help.tableList)}
        <div className="toolbar">
          {viewSwitch}
          {chapterPicker}
          <Link href={`/tables/${table}/new`}>
            <button type="button" className="primary">
              {T.list.add}
            </button>
          </Link>
        </div>
        {table === "story" ? (
          <StoryTree chapterId={chapterId} />
        ) : table === "idea" ? (
          <IdeaTree key={chapterId} chapterId={chapterId} />
        ) : (
          <CharacterTree key={chapterId} chapterId={chapterId} />
        )}
      </>
    );
  }

  // 書き方は一覧と編集を一つの画面に並べる(`?view=list` で他と同じ表)
  if (styleEditor) {
    return (
      <>
        <PageTitle kind={table} record={null} />
        {heading(table, T.help.styleEditor)}
        <StylePreferenceEditor />
      </>
    );
  }

  const sortBy = (key: string) => {
    const next = nextSort(meta, sort, order, key);
    rememberSort(table, next);
    setParams(next);
  };

  // 列名の query で絞り込んでいるもの(参照列のセルをクリックすると増える)。見出しに出す作品は除く
  const filters = [...search.entries()].filter(
    ([key]) => !RESERVED.has(key) && !(storyId && key === "story_id")
      && meta.columns.some((c) => c.key === key),
  );
  const toggle = (id: number) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  };
  const removeSelected = async () => {
    if (!bulkDelete || selected.size === 0 || !window.confirm(T.list.confirmDeleteSelected(selected.size))) return;
    setDeleting(true);
    setError(null);
    try {
      await bulkDelete([...selected]);
      setReload((n) => n + 1);
    } catch (e) {
      setError(T.record.deleteFailed(e instanceof Error ? e.message : String(e)));
    } finally {
      setDeleting(false);
    }
  };

  const openRow = (id: string, e: OpenModifiers) => {
    if (!sidePanel || inNewTab(e)) return openPage(`/tables/${table}/${id}`, e);
    if (Number(id) === side || (sideDirty.current && !window.confirm(T.overview.confirmDiscardPlot))) return;
    sideDirty.current = false;
    setSide(Number(id));
  };

  const filterLabel = (key: string, value: string) => {
    const column = meta.columns.find((c) => c.key === key)!;
    const shown = value === "null" ? T.list.empty : column.references ? labelOf(data?.labels, key, value) : value;
    return `${column.key}: ${shown}`;
  };

  const list = (
    <>
      <PageTitle kind={table} record={recordName} />
      {storyId && (
        <div className="hint">
          <Link href="/tables/story">{T.list.stories}</Link> /{" "}
          <Link href={`/tables/story/${storyId}`}>
            <NameId name={storyLabel} id={storyId} />
          </Link>
        </div>
      )}
      {heading(title, T.help.tableList)}
      <div className="toolbar">
        {viewSwitch}
        {chapterPicker}
        <form
          style={{ display: "contents" }}
          onSubmit={(e) => {
            e.preventDefault();
            setParam("q", q);
          }}
        >
          <input type="search" placeholder={T.list.searchPlaceholder} value={q} onChange={(e) => setQ(e.target.value)} />
          <button type="submit">{T.list.search}</button>
        </form>
        {filters.length > 0 && (
          <span className="chips">
            {filters.map(([key, value]) => (
              <button key={key} type="button" className="chip on" title={T.list.removeFilter} onClick={() => setParam(key, null)}>
                {filterLabel(key, value)} ×
              </button>
            ))}
          </span>
        )}
        {creatable && (
          <Link href={`/tables/${table}/new`}>
            <button type="button" className="primary">
              {T.list.add}
            </button>
          </Link>
        )}
        {bulkDelete && (
          <button type="button" className="danger" disabled={selected.size === 0 || deleting} onClick={removeSelected}>
            {T.list.deleteSelected(selected.size)}
          </button>
        )}
      </div>
      {error && <div className="status error">{error}</div>}
      <ListTable
        meta={meta}
        data={data}
        sort={sort}
        order={order}
        onSort={sortBy}
        onOpen={(id, e) => openRow(id, e)}
        onFilter={(key, value) => setParam(key, value)}
        selection={bulkDelete ? {
          selected,
          onToggle: toggle,
          onToggleAll: () => {
            const pageIds = (data?.items ?? []).map((item) => Number(item.id));
            setSelected(pageIds.every((id) => selected.has(id)) ? new Set() : new Set(pageIds));
          },
        } : undefined}
      />
      {showAll ? (
        <div className="pager">{T.list.allRows(total)}</div>
      ) : (
        <Pager offset={offset} size={PAGE} total={total} onOffset={(next) => setParam("offset", String(next))} />
      )}
    </>
  );
  if (!sidePanel || side === null) return list;
  return (
    <div className="list-split">
      <div className="list-split-main">{list}</div>
      <PlotRecordPanel
        key={side}
        plotId={side}
        onDirty={onSideDirty}
        onStep={(id, e) => (inNewTab(e) ? openInNewTab(`/tables/plot/${id}`) : setSide(id))}
        onChanged={() => void loadList()}
        onClose={() => {
          sideDirty.current = false;
          setSide(null);
        }}
        onLeave={(url, e) => openPage(url, e)}
      />
    </div>
  );
}
