"use client";

import { useRouter, useSearchParams } from "next/navigation";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type MouseEvent,
  type PointerEvent,
} from "react";
import { addEpisode, type EpisodeDraft } from "@/components/EpisodeFields";
import Modal from "@/components/Modal";
import EpisodePanel, { EpisodePanelHint, type EpisodePanelState } from "@/components/overview/EpisodePanel";
import EventPane, { useLinkedPane } from "@/components/overview/EventPane";
import FocusEventList, { EventDigestList } from "@/components/overview/FocusEventList";
import PlotModal, { type PlotEdit } from "@/components/overview/PlotModal";
import { TimelineAxis, TimelineLines } from "@/components/TimelineAxis";
import { newEpisodeUrl } from "@/components/NewEpisodeModal";
import ReferenceSelect, { invalidateOptions } from "@/components/ReferenceSelect";
import Tooltip, { useTooltip } from "@/components/Tooltip";
import {
  getOverview,
  updateEpisodes,
  updateEpisodesAndPlots,
  getRecord,
  commitPlot,
  deletePlot,
  type OverviewEpisode,
  type OverviewEvent,
  type OverviewPlot,
  type OverviewResponse,
  type Rec,
} from "@/lib/api";
import { PageTitle } from "@/lib/meta";
import { inNewTab, openInNewTab, useOpenPage, type OpenModifiers } from "@/lib/openPage";
import { trackSaving, useSaveShortcut } from "@/lib/saving";
import { CalendarProvider, convertForWrite, useStoryScope } from "@/lib/scope";
import { fromDayNumber, formatStamp, shiftDays, type Calendar } from "@/lib/stamp";
import PageHelp from "@/components/PageHelp";
import { T } from "@/lib/text";
import {
  DEFAULT_VIEW,
  DRAG_THRESHOLD,
  ITEM_GAP,
  ITEM_HEIGHT,
  axisTicksOf,
  dayOf,
  dragSteps,
  savedView,
  scaleOf,
  snapDay,
  timeSpan,
  zoomed,
  type Scale,
  type Span,
  type View,
} from "@/lib/timelineAxis";
import { useRefresh } from "@/lib/refresh";

// 縮尺と詰め方・絞り込みを覚えておく localStorage のキー。話のタイムラインとは別に覚える
const VIEW_STORAGE_KEY = "overview-view";
const FILTER_STORAGE_KEY = "overview-filter";
// フォーカス(画面に見えている日付の範囲の出来事を、時刻の順に一覧にして本文まで出す見方)にしているかを覚えておくキー
const FOCUS_STORAGE_KEY = "overview-focus";
// フォーカスの縮尺。一日を高さを決めた一行にする。戻しても縮尺はこのまま
const FOCUS_ZOOM = { unit: "row", count: 1 } as const;
// 画面より長い出来事の一覧の列の幅(px)
const WIDE_LIST_WIDTH = 260;
// 話の列の筋の幅(px)
const EPISODE_LANE_WIDTH = 160;
// プロット・出来事の列の筋の幅と、筋の左右の余白(px)。札は筋の幅から余白を引いた幅で、余白に親子を結ぶ線を通す
const TREE_LANE_WIDTH = 150;
const TREE_LANE_PAD = 8;
// プロット・出来事の札を描くとき上下に空ける幅(px)。続けて置いた札どうしが接して見えないようにし、その間に親子の線を通せるようにする
const TREE_MARGIN = 2;

// origin はプロットを、minSize は出来事を絞る
type Filter = { origin: "all" | "ai" | "user"; minSize: number };
const DEFAULT_FILTER: Filter = { origin: "all", minSize: 0 };

function savedFilter(): Filter {
  try {
    const saved = JSON.parse(localStorage.getItem(FILTER_STORAGE_KEY) ?? "null");
    return {
      origin: saved?.origin === "ai" || saved?.origin === "user" ? saved.origin : "all",
      minSize: Number.isFinite(saved?.minSize) ? Number(saved.minSize) : 0,
    };
  } catch {
    return DEFAULT_FILTER;
  }
}

type Placed = { episode: OverviewEpisode; y: number; height: number; lane: number };
type Packed = { placed: Placed[]; lanes: number };
type TimeRange = { start: string; end: string | null };
// 軸に並べる期間(日)。章の話の期間で、溜めた変更で章の話をその外へ動かしたら、そこまで広げる
type Bounds = { from: number; to: number };
// 掴んだ札。mode は、move が札ごと動かす、start・end が上端・下端を動かして期間を変える。
// out・in はプロットの札の右・左の丸点から線を引く(out は落とした先を子に、in は落とした先を親にする。札は動かさない)。
// over は重ねた先のプロット、blocked は重ねても結べないプロット(結ぶと親子が輪になる)
type DragMode = "move" | "start" | "end" | "out" | "in";
type Drag = {
  kind: "episode" | "plot";
  id: number;
  mode: DragMode;
  startX: number;
  startY: number;
  dx: number;
  dy: number;
  over: number | null;
  blocked: Set<number>;
};
const isWire = (mode: DragMode) => mode === "out" || mode === "in";
// 押した親子の線と、押した所(プロットの列の中の位置)
type PickedLink = { parent: number; child: number; x: number; y: number };
// 溜めた変更。札を動かす・親子を結ぶ・外すたびには書かず、ここに溜めて保存のボタンでまとめて書く。
// 値は変えたあとの値で、db の値に戻したら外す。parent は undefined なら親を変えていない、null なら親を外す。
// range は話の付かないプロットだけ(話の付いたプロットは話の時刻に置くので、話を動かす)
type PlotChange = { range?: TimeRange; parent?: number | null };
type Pending = { episodes: Map<number, TimeRange>; plots: Map<number, PlotChange> };
const NO_PENDING: Pending = { episodes: new Map(), plots: new Map() };
const sameRange = (a: TimeRange, b: TimeRange) => a.start === b.start && a.end === b.end;

/** 時刻を軸の期間の中に切り詰めた始まりと終わり(日)。期間をはみ出す章の外の話・出来事は、期間の端までを描く */
function clipped(start: unknown, end: unknown, bounds: Bounds, calendar: Calendar | null) {
  const clamp = (day: number) => Math.min(Math.max(day, bounds.from), bounds.to);
  const last = dayOf(end, calendar);
  return { start: clamp(dayOf(start, calendar) ?? 0), end: last === null ? null : clamp(last) };
}

/** 話の札を、重ならないよう筋に振り分ける(話のタイムラインと同じく、上から空いた筋に入れる) */
function pack(episodes: OverviewEpisode[], scale: Scale, bounds: Bounds, calendar: Calendar | null): Packed {
  const laneEnds: number[] = [];
  const placed = episodes.map((episode) => {
    const { start, end } = clipped(episode.start, episode.end, bounds, calendar);
    const y = scale.toY(start);
    const height = Math.max(ITEM_HEIGHT, end === null ? 0 : scale.toY(end) - y);
    let lane = laneEnds.findIndex((laneEnd) => laneEnd <= y);
    if (lane < 0) lane = laneEnds.length;
    laneEnds[lane] = y + height + ITEM_GAP;
    return { episode, y, height, lane };
  });
  return { placed, lanes: Math.max(1, laneEnds.length) };
}

/**
 * 話を書く欄を、話の作品の暦の桁に直す。見取り図はどの話も選んだ章の暦で出すが、
 * 入口は話ごとにその作品の暦で時刻を読む(同じ時期のほかの作品が別の暦を持つとき)
 */
function toStoryCalendar(form: Rec, storyId: number, calendar: Calendar | null): Promise<Rec> {
  return convertForWrite(form, ["start", "end"], calendar, { story_id: storyId });
}

// プロット・出来事の札。親子を持つ札を、親の右に子を置いて並べる
type Card = { id: number; start: string; end: string | null };
type PlacedCard<T extends Card> = { item: T; y: number; height: number; lane: number };
// 札が取る上端・下端(px)。終わりと次の始まりが同じ時刻の札は、同じ筋に隙間なく続けて置く(描くときに上下を TREE_MARGIN ずつ空ける)
type Cell<T extends Card> = { item: T; lane: number; top: number; bottom: number };
type Tree<T extends Card> = { placed: PlacedCard<T>[]; lanes: number };

type Slot = { lane: number; top: number; bottom: number };
const collides = (a: Slot[], b: Slot[]) =>
  a.some((x) => b.some((y) => x.lane === y.lane && x.top < y.bottom && y.top < x.bottom));
const shiftCells = <C extends Slot>(cells: C[], by: number) => cells.map((cell) => ({ ...cell, lane: cell.lane + by }));

/**
 * プロット・出来事の札を筋に振り分ける。親子のある札は家族(根と子孫)を一かたまりで組み、子は親のすぐ右の筋に置く。
 * 子の筋がすでに埋まっていれば、子の下の家族ごと右へずらし、親子が必ず隣り合うようにする。
 * 家族と親子の無い札(札一枚の家族)を、根の rank の大きい順(同じなら時刻の早い順)に、空いた一番左の筋から置く。
 * 家族の中の子も同じ順に組むので、rank の大きい札ほど左に寄る。家族の札が並んでいるあいだは、
 * その左端から右端までの筋を家族のものとし、ほかの家族・札を間に挟まない。時期が重ならなければ左端の筋に戻る
 */
function packTree<T extends Card>(
  items: T[],
  parentOf: (item: T) => number | null,
  rank: (item: T) => number,
  scale: Scale,
  bounds: Bounds,
  calendar: Calendar | null,
): Tree<T> {
  const startOf = (item: T) => dayOf(item.start, calendar) ?? 0;
  const timed = items
    .filter((item) => dayOf(item.start, calendar) !== null)
    .sort((a, b) => rank(b) - rank(a) || startOf(a) - startOf(b) || a.id - b.id);
  const ids = new Set(timed.map((item) => item.id));
  const children = new Map<number, T[]>();
  for (const item of timed) {
    const parent = parentOf(item);
    if (parent != null && ids.has(parent)) children.set(parent, [...(children.get(parent) ?? []), item]);
  }
  const isRoot = (item: T) => {
    const parent = parentOf(item);
    return parent == null || !ids.has(parent);
  };
  const seen = new Set<number>();
  /** 根を筋 0 に置いた家族の札。子の家族は、組み終えた札と重ならない一番左(親の右の筋から)へずらして足す */
  const family = (item: T): Cell<T>[] => {
    seen.add(item.id);
    const { start, end } = clipped(item.start, item.end, bounds, calendar);
    const top = scale.toY(start);
    const height = Math.max(ITEM_HEIGHT, end === null ? 0 : scale.toY(end) - top);
    const cells: Cell<T>[] = [{ item, lane: 0, top, bottom: top + height }];
    for (const child of children.get(item.id) ?? []) {
      if (seen.has(child.id)) continue;
      const sub = family(child);
      let by = 1;
      while (collides(shiftCells(sub, by), cells)) by++;
      cells.push(...shiftCells(sub, by));
    }
    return cells;
  };
  /** 札が、その時期に並んでいる家族の札の左端から右端までの筋に入るか(同じ筋で重なるときも入る) */
  const inside = (cell: Slot, group: Slot[]) => {
    const lanes = group.filter((other) => other.top < cell.bottom && cell.top < other.bottom).map((other) => other.lane);
    return lanes.length > 0 && Math.min(...lanes) <= cell.lane && cell.lane <= Math.max(...lanes);
  };
  const clash = (a: Slot[], b: Slot[]) => a.some((cell) => inside(cell, b)) || b.some((cell) => inside(cell, a));
  // 置いた家族(親子の無い札は札一枚の家族)
  const groups: Cell<T>[][] = [];
  const put = (item: T) => {
    const cells = family(item);
    // 時期の重なる家族だけと比べる(札どうしの比べ合いは、札が多いと重くなる)
    const top = Math.min(...cells.map((cell) => cell.top));
    const bottom = Math.max(...cells.map((cell) => cell.bottom));
    const near = groups.filter((group) => group.some((cell) => cell.top < bottom && top < cell.bottom));
    let by = 0;
    while (near.some((group) => clash(shiftCells(cells, by), group))) by++;
    groups.push(shiftCells(cells, by));
  };
  for (const item of timed) if (isRoot(item)) put(item);
  // 親をたどると輪になる札は根から届かないので、残りを根として置く
  for (const item of timed) if (!seen.has(item.id)) put(item);
  const placed = groups.flat().map(({ item, lane, top, bottom }) => ({ item, lane, y: top, height: bottom - top }));
  return { placed, lanes: Math.max(1, ...placed.map((one) => one.lane + 1)) };
}

const laneLeft = (lane: number) => lane * TREE_LANE_WIDTH + TREE_LANE_PAD;
const laneRight = (lane: number) => (lane + 1) * TREE_LANE_WIDTH - TREE_LANE_PAD;

/**
 * 親の札の右から子の札の左へ、筋の間の余白で折れる線(出来事のタイムラインと同じ)。
 * 子が隣より右の筋にあれば、横の線は間の筋が空いた高さに通す。その高さが親の期間の外なら、親のすぐ右の余白で縦に折ってから渡る
 */
function treeLinks<T extends Card>(placed: PlacedCard<T>[], parentOf: (item: T) => number | null) {
  const byId = new Map(placed.map((one) => [one.item.id, one]));
  // 筋ごとの札の上端・下端。親子の線が、間の筋の札を横切らない高さを探すのに使う
  const byLane = new Map<number, PlacedCard<T>[]>();
  for (const one of placed) byLane.set(one.lane, [...(byLane.get(one.lane) ?? []), one]);
  const clear = (from: number, to: number, y: number) => {
    for (let lane = from; lane < to; lane++)
      if ((byLane.get(lane) ?? []).some((one) => one.y + TREE_MARGIN <= y && y <= one.y + one.height - TREE_MARGIN))
        return false;
    return true;
  };
  return placed.flatMap((child) => {
    const parentId = parentOf(child.item);
    const parent = parentId == null ? undefined : byId.get(parentId);
    if (!parent) return [];
    const y2 = child.y + ITEM_HEIGHT / 2;
    const [low, high] = [parent.y + 4, parent.y + parent.height - 4];
    const near = Math.min(Math.max(y2, parent.y + ITEM_HEIGHT / 2), high);
    const between = [...Array(Math.max(0, child.lane - parent.lane - 1)).keys()].flatMap(
      (i) => byLane.get(parent.lane + 1 + i) ?? [],
    );
    const across =
      [near, ...between.flatMap((one) => [one.y, one.y + one.height])]
        .sort((a, b) => Number(b >= low && b <= high) - Number(a >= low && a <= high) || Math.abs(a - y2) - Math.abs(b - y2))
        .find((y) => clear(parent.lane + 1, child.lane, y)) ?? near;
    const [x1, x2] = [laneRight(parent.lane), laneLeft(child.lane)];
    const xm = x2 - TREE_LANE_PAD;
    const out = Math.min(Math.max(across, low), high);
    const d =
      out === across
        ? `M ${x1} ${across} H ${xm} V ${y2} H ${x2}`
        : `M ${x1} ${out} H ${x1 + TREE_LANE_PAD} V ${across} H ${xm} V ${y2} H ${x2}`;
    return [{ key: `${parent.item.id}-${child.item.id}`, parent: parent.item.id, child: child.item.id, d }];
  });
}

const draftOf = (record: Record<string, unknown>): EpisodeDraft => ({
  start: (record.start as string | null) ?? null,
  end: (record.end as string | null) ?? null,
  title: String(record.title ?? ""),
  plot: String(record.plot_text ?? ""),
});

/** 札(プロット・出来事)が期間(日)に重なるか */
function overlapsPeriod(item: Card, period: { from: number; to: number }, calendar: Calendar | null): boolean {
  const start = dayOf(item.start, calendar);
  if (start === null) return false;
  return start < period.to && (dayOf(item.end, calendar) ?? start) >= period.from;
}

/** 話の期間(日)。一点の話と、日の途中に始まる・終わる話は、その日をまるごと含める */
function periodOf(draft: EpisodeDraft | null, calendar: Calendar | null): { from: number; to: number } | null {
  const start = dayOf(draft?.start, calendar);
  if (start === null) return null;
  const end = dayOf(draft?.end, calendar) ?? start;
  const from = Math.floor(start);
  return { from, to: Math.max(Math.ceil(end), from + 1) };
}

export default function OverviewPage() {
  const router = useRouter();
  const search = useSearchParams();
  const storyId = Number(search.get("story_id")) || null;
  // 時刻は選んだ章の暦で数える。API も同じ暦で時刻を出す
  const scope = useStoryScope(storyId);
  const calendar = scope?.calendar ?? null;

  const [data, setData] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<View>(DEFAULT_VIEW);
  const [filter, setFilter] = useState<Filter>(DEFAULT_FILTER);
  const [focus, setFocus] = useState(false);
  useEffect(() => {
    let focused = false;
    try {
      focused = localStorage.getItem(FOCUS_STORAGE_KEY) === "true";
    } catch {
      // 読めなければ見取り図で開く
    }
    const saved = savedView(VIEW_STORAGE_KEY);
    setView(focused ? { ...saved, ...FOCUS_ZOOM } : saved);
    setFocus(focused);
    setFilter(savedFilter());
  }, []);
  // viewport は見える高さ、rest は時間の軸を除いた見える幅(フォーカスで出来事の筋を広げるのに使う)
  const [box, setBox] = useState({ viewport: 0, head: 0, rest: 0 });
  const [screen, setScreen] = useState(0);
  // フォーカスの一覧に出す出来事を決める、画面に見えている所の上端(px)
  const [scrollTop, setScrollTop] = useState(0);
  // 押した出来事のモーダル(読むだけ)
  const [selected, setSelected] = useState<OverviewEvent | null>(null);
  // 押した・足す話の付かないプロットのモーダル
  const [plotEdit, setPlotEdit] = useState<PlotEdit | null>(null);
  const [savingPlot, setSavingPlot] = useState(false);
  const [plotError, setPlotError] = useState<string | null>(null);
  const [episodePanel, setEpisodePanel] = useState<EpisodePanelState | null>(null);
  // 三分割(左に話の列、真ん中に話の枠、右にプロットと出来事)にするか。フォーカスでは常に、見取り図では話の枠を開いているあいだ。
  // 右は、フォーカスでは出来事の一覧、見取り図ではプロットと出来事の札(話の日に重なるものだけ)
  const split = focus || episodePanel !== null;
  const overviewOpen = split && !focus;
  // 押して開こうとしている話。読み終わる前に別の話を押したら、前の話の読み終わりは捨てる
  const openingEpisode = useRef<number | null>(null);
  const [savingEpisode, setSavingEpisode] = useState(false);
  const [panelError, setPanelError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [pending, setPending] = useState<Pending>(NO_PENDING);
  const [applying, setApplying] = useState(false);
  const pendingCount = pending.episodes.size + pending.plots.size;
  const [link, setLink] = useState<PickedLink | null>(null);
  const openPage = useOpenPage();
  const scrollRef = useRef<HTMLDivElement | null>(null);
  // 見取り図で話の枠を開いたときの右のプロット・出来事の札の枠。縦のスクロールを左の話の列と揃える
  const linked = useLinkedPane(scrollRef);
  const scrolledFor = useRef<number | null>(null);
  // 軸を組み直す前に画面の上端にあった時刻。組み直しても、同じ時刻を上端に置き直す
  const keepDay = useRef<number | null>(null);
  const { tip, show, hide } = useTooltip();
  const zoomIn = zoomed(view, -1);
  const zoomOut = zoomed(view, 1);

  const remember = (key: string, value: unknown) => {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // 覚えられなくても、この画面の中では効く
    }
  };
  const changeView = (changes: Partial<View>) => {
    const next = { ...view, ...changes };
    setView(next);
    remember(VIEW_STORAGE_KEY, next);
  };
  const changeFilter = (changes: Partial<Filter>) => {
    const next = { ...filter, ...changes };
    setFilter(next);
    remember(FILTER_STORAGE_KEY, next);
  };
  const navigate = useCallback(
    (changes: Record<string, string | number | null>) => {
      const params = new URLSearchParams(search.toString());
      for (const [key, value] of Object.entries(changes)) {
        if (value === null || value === "") params.delete(key);
        else params.set(key, String(value));
      }
      router.replace(`/overview?${params}`);
    },
    [router, search],
  );

  useEffect(() => {
    if (storyId === null) return;
    let alive = true;
    setData(null);
    setPending(NO_PENDING);
    getOverview({ story_id: storyId })
      .then((result) => {
        if (!alive) return;
        setData(result);
        setError(null);
      })
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
    };
  }, [storyId]);

  /** 読んである期間を読み直す */
  const reread = () => getOverview({ story_id: storyId!, since: data?.since, until: data?.until });
  // 更新ボタンでは、溜めた変更を残したまま読み直す。保存・ドラッグの途中は読み直さない
  useRefresh(
    storyId === null
      ? null
      : async () => {
          if (applying || drag !== null) return;
          try {
            setData(await reread());
            setError(null);
          } catch (e) {
            setError(e instanceof Error ? e.message : String(e));
          }
        },
  );

  const scrollBoxRef = useCallback((element: HTMLDivElement | null) => {
    scrollRef.current = element;
    if (!element) return;
    const measure = () => {
      const head = element.querySelector<HTMLElement>(".timeline-head")?.offsetHeight ?? 0;
      const axis = element.querySelector<HTMLElement>(".timeline-axis")?.offsetWidth ?? 0;
      setBox({ viewport: Math.max(0, element.clientHeight - head), head, rest: Math.max(0, element.clientWidth - axis) });
    };
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // 作品の名前。話の吹き出しに出す
  const storyNames = useMemo(() => {
    const map = new Map<number, string>();
    if (data) map.set(data.story_id, data.story_name ?? T.nameId(null, data.story_id));
    for (const episode of data?.episodes ?? [])
      if (!map.has(episode.story_id)) map.set(episode.story_id, episode.story_name ?? T.nameId(null, episode.story_id));
    return map;
  }, [data]);
  const storyLabel = (id: number) => storyNames.get(id) ?? T.nameId(null, id);

  // 溜めた変更を当てた話とプロット。札の置き場所も、親子・子孫のたどり方も、この値で決める。
  // 話の付いたプロットは話の時刻に置くので、溜めた話の時刻に一緒に動かす
  const shown = useMemo(() => {
    if (!data) return null;
    return {
      episodes: data.episodes.map((episode) => ({ ...episode, ...pending.episodes.get(episode.id) })),
      plots: data.plots.map((plot) => {
        const change = pending.plots.get(plot.id);
        const range = plot.episode_id !== null ? pending.episodes.get(plot.episode_id) : change?.range;
        return { ...plot, ...range, ...(change?.parent !== undefined ? { parent_plot_id: change.parent } : {}) };
      }),
    };
  }, [data, pending]);
  const episodes = useMemo(() => shown?.episodes ?? [], [shown]);
  // 開いた話に結んだ出来事(`episode_event`)。線は引かず、選んだときだけ強調する
  const linkedEventIds = useMemo(
    () => new Set(episodes.find((episode) => episode.id === episodePanel?.id)?.event_ids ?? []),
    [episodes, episodePanel?.id],
  );

  // 絞り込んだプロットと出来事
  const plots = useMemo(
    () =>
      (shown?.plots ?? []).filter(
        (plot) => filter.origin === "all" || (filter.origin === "ai" ? plot.origin === "ai" : plot.origin !== "ai"),
      ),
    [shown, filter],
  );
  const events = useMemo(
    () => (data?.events ?? []).filter((event) => event.size.total >= filter.minSize),
    [data, filter],
  );
  const names = useMemo(
    () => new Map((data?.characters ?? []).map((character) => [character.id, character.name ?? `#${character.id}`])),
    [data],
  );
  // 子を持つ出来事(企て)
  const parentIds = useMemo(
    () => new Set((data?.events ?? []).map((event) => event.parent_event_id).filter((id) => id != null)),
    [data],
  );

  // 軸は章の話の期間(API が読む期間)だけにする。章の外の話・プロット・出来事は、その期間に掛かるものだけを期間の中に切り詰めて置き、
  // 軸を広げない(広げると、章と関わりの無い時期まで延びてスクロールしきれない)
  const bounds: Bounds | null = useMemo(() => {
    if (!scope || !data) return null;
    const since = dayOf(data.since, scope.calendar);
    const until = dayOf(data.until, scope.calendar);
    if (since === null || until === null) return null;
    let [from, to] = [since, until];
    for (const episode of episodes) {
      const start = dayOf(episode.start, scope.calendar);
      if (!episode.in_story || start === null) continue;
      from = Math.min(from, start);
      to = Math.max(to, dayOf(episode.end, scope.calendar) ?? start);
    }
    return { from, to };
  }, [data, episodes, scope]);
  const spans: Span[] = useMemo(() => {
    if (!scope || !bounds) return [];
    const all: Span[] = [timeSpan(bounds.from, bounds.to)];
    for (const item of [...episodes, ...plots, ...events]) {
      if (dayOf(item.start, scope.calendar) === null) continue;
      const { start, end } = clipped(item.start, item.end, bounds, scope.calendar);
      all.push(timeSpan(start, end));
    }
    return all;
  }, [bounds, episodes, plots, events, scope]);
  const scale = useMemo(
    () => scaleOf(spans, null, view, box.viewport, calendar),
    [spans, view, box.viewport, calendar],
  );
  // 真ん中の枠の話の期間(日)。枠を閉じていれば null
  const panelDraft = episodePanel?.draft ?? null;
  const period = useMemo(() => periodOf(panelDraft, calendar), [panelDraft, calendar]);
  // 見取り図のプロット・出来事の列に置く札。話の枠を開いているあいだは、その期間に重なるものだけ
  const columnPlots = useMemo(() => {
    if (focus) return [];
    return overviewOpen && period ? plots.filter((plot) => overlapsPeriod(plot, period, calendar)) : plots;
  }, [plots, calendar, focus, overviewOpen, period]);
  const columnEvents = useMemo(() => {
    if (focus) return [];
    return overviewOpen && period ? events.filter((event) => overlapsPeriod(event, period, calendar)) : events;
  }, [events, calendar, focus, overviewOpen, period]);
  // 画面より長い出来事(始まりが画面の上、終わりが画面の下の外)。札にすると画面を埋めるので、出来事の最初の列に一覧で出す。
  // スクロールのたびに札を置き直さないよう、どれが長いかが変わったときだけ組み直す
  const wideKey = (() => {
    if (!scale || box.viewport === 0) return "";
    const [from, to] = [scale.fromY(scrollTop), scale.fromY(scrollTop + box.viewport)];
    return columnEvents
      .filter((event) => {
        const start = dayOf(event.start, calendar);
        const end = dayOf(event.end, calendar);
        return start !== null && end !== null && start < from && end > to;
      })
      .map((event) => event.id)
      .join(",");
  })();
  const wideEvents = useMemo(() => {
    const ids = new Set(wideKey.split(",").filter(Boolean).map(Number));
    return columnEvents
      .filter((event) => ids.has(event.id))
      .sort((a, b) => (dayOf(a.start, calendar) ?? 0) - (dayOf(b.start, calendar) ?? 0) || a.id - b.id);
  }, [columnEvents, wideKey, calendar]);
  const eventPack: Tree<OverviewEvent> = useMemo(() => {
    if (!scale || !bounds || focus) return { placed: [], lanes: 1 };
    const wide = new Set(wideEvents.map((event) => event.id));
    return packTree(
      columnEvents.filter((event) => !wide.has(event.id)),
      (event) => event.parent_event_id,
      (event) => event.importance,
      scale,
      bounds,
      calendar,
    );
  }, [columnEvents, wideEvents, scale, bounds, calendar, focus]);
  const plotPack: Tree<OverviewPlot> = useMemo(() => {
    if (!scale || !bounds || focus) return { placed: [], lanes: 1 };
    return packTree(columnPlots, (plot) => plot.parent_plot_id, () => 0, scale, bounds, calendar);
  }, [columnPlots, scale, bounds, calendar, focus]);
  // フォーカスの一覧。真ん中の枠で話を書いているあいだはその期間に重なる出来事、
  // ほかは話の列に見えている日付の範囲に始まりか終わりが入る出来事を、時刻の順に並べる
  const focusEvents = useMemo(() => {
    if (!focus || !scale) return [];
    const [from, to] = [scale.fromY(scrollTop), scale.fromY(scrollTop + box.viewport)];
    const inside = (day: number | null) => day !== null && day >= from && day <= to;
    return events
      .filter((event) =>
        period
          ? overlapsPeriod(event, period, calendar)
          : inside(dayOf(event.start, calendar)) || inside(dayOf(event.end, calendar)),
      )
      .sort((a, b) => (dayOf(a.start, calendar) ?? 0) - (dayOf(b.start, calendar) ?? 0) || a.id - b.id);
  }, [focus, scale, events, scrollTop, box.viewport, calendar, period]);
  const ticks = useMemo(
    () => (scale ? axisTicksOf(scale, spans, view.squeeze, screen, box.viewport, calendar) : []),
    [scale, spans, view.squeeze, screen, box.viewport, calendar],
  );
  // 話の列。どの作品の話も一つの列に並べ、章の外の話は灰色で描く
  const episodePack = useMemo(() => {
    if (!scale || !bounds) return { placed: [], lanes: 1 };
    const byTime = [...episodes].sort(
      (a, b) => (dayOf(a.start, calendar) ?? 0) - (dayOf(b.start, calendar) ?? 0) || a.id - b.id,
    );
    return pack(byTime, scale, bounds, calendar);
  }, [scale, bounds, episodes, calendar]);
  // 話の列の幅。フォーカスでは左の三分の一の残りを埋め、空いた所を押して話を足しやすくする
  const episodeWidth = Math.max(episodePack.lanes * EPISODE_LANE_WIDTH, split ? box.rest : 0);

  /**
   * 見取り図とフォーカスを切り替える。フォーカスに入るときは縮尺を 1day(一日一行)に固定し、戻しても 1day のまま。
   * 切り替えると軸が組み直るので、画面の上端にあった日を上端に置き直す
   */
  const changeFocus = (next: boolean) => {
    const element = scrollRef.current;
    if (element && scale) keepDay.current = scale.fromY(element.scrollTop);
    setLink(null);
    hide();
    setFocus(next);
    remember(FOCUS_STORAGE_KEY, next);
    if (next) changeView(FOCUS_ZOOM);
  };
  // 読み込んだら、章の最初の話が画面の上の方に来るようにスクロールする
  useLayoutEffect(() => {
    const element = scrollRef.current;
    const first = data?.episodes.find((episode) => episode.in_story);
    if (!element || !scale || !first || storyId === null || scrolledFor.current === storyId) return;
    scrolledFor.current = storyId;
    element.scrollTop = Math.max(0, scale.toY(dayOf(first.start, calendar) ?? 0) - box.viewport / 4);
  }, [data, scale, storyId, box.viewport, calendar]);

  // 見取り図とフォーカスを切り替えたら、切り替える前に上端にあった時刻を上端に置き直す。画面の高さが変わって縮尺の px が変わったときも
  // (見取り図とフォーカスで凡例の行数が変わるときなど)、前の縮尺で上端にあった時刻を上端に置き直す
  const scaleRef = useRef(scale);
  useLayoutEffect(() => {
    const previous = scaleRef.current;
    scaleRef.current = scale;
    const element = scrollRef.current;
    if (!element || !scale) return;
    if (keepDay.current === null && previous && previous.pxPerDay !== scale.pxPerDay && previous.height > 0)
      keepDay.current = previous.fromY(element.scrollTop);
    if (keepDay.current === null) return;
    element.scrollTop = scale.toY(keepDay.current);
    keepDay.current = null;
  }, [scale]);

  const onScroll = () => {
    const element = scrollRef.current;
    if (!element || box.viewport === 0) return;
    setScreen(Math.floor(element.scrollTop / box.viewport));
    setScrollTop(element.scrollTop);
    // 右のプロット・出来事の札の枠を、左の話の列と同じ高さに合わせる
    linked.follow(element.scrollTop);
  };

  const draft = episodePanel?.draft ?? null;
  const saved = episodePanel?.saved ?? null;
  const timeChanged = !!draft && (saved === null || draft.start !== saved.start || draft.end !== saved.end);
  const titleChanged = !!draft && draft.title !== (saved?.title ?? "");
  const plotChanged = !!draft && draft.plot !== (saved?.plot ?? "");
  // 足す話は、押した所から入れた時刻だけなら書きかけに数えない
  const dirty =
    episodePanel !== null &&
    (titleChanged || plotChanged || (episodePanel.id !== null && timeChanged));
  const canSave =
    !!draft && !savingEpisode && !!draft.start && (episodePanel?.id === null || dirty);

  const plotDirty =
    !!plotEdit && (plotEdit.form.name !== plotEdit.saved.name || plotEdit.form.text !== plotEdit.saved.text);
  const canSavePlot = plotDirty && !savingPlot && !!plotEdit?.form.name.trim();

  useEffect(() => {
    if (!dirty && !plotDirty && pendingCount === 0) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty, plotDirty, pendingCount]);

  /** 溜めた変更を捨てる。捨ててよいかを尋ね、捨てないなら false */
  const discardPending = () => {
    if (pendingCount > 0 && !window.confirm(T.timeline.confirmDiscard(pendingCount))) return false;
    setPending(NO_PENDING);
    return true;
  };

  /** 左の枠の話を閉じる。書きかけがあれば捨ててよいかを尋ね、捨てないなら false */
  const closeEpisode = () => {
    if (dirty && !window.confirm(T.overview.confirmDiscardEpisode)) return false;
    setEpisodePanel(null);
    setPanelError(null);
    return true;
  };

  /** プロットのモーダルを閉じる。書きかけがあれば捨ててよいかを尋ね、捨てないなら false */
  const closePlot = () => {
    if (plotDirty && !window.confirm(T.overview.confirmDiscardPlot)) return false;
    setPlotEdit(null);
    setPlotError(null);
    return true;
  };

  /**
   * 押した話を真ん中の枠に開いて直せるようにする(見取り図は三分割になる)。時刻は db の値、タイトル・プロットは開くときに引く。
   * 前の枠に書きかけがあれば捨ててよいかを尋ねる
   */
  const openEpisodePanel = (episode: OverviewEpisode) => {
    if (episodePanel?.id === episode.id || !closeEpisode()) return;
    setMessage(null);
    openingEpisode.current = episode.id;
    const original = data?.episodes.find((one) => one.id === episode.id) ?? episode;
    getRecord("episode", episode.id)
      .then((r) => {
        if (openingEpisode.current !== episode.id) return;
        const record = draftOf(r.record);
        const loaded = { ...record, start: original.start, end: original.end };
        setEpisodePanel({ id: episode.id, label: T.nameId(loaded.title, episode.id), saved: loaded, draft: loaded });
      })
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
  };

  /** 押したプロットを開く。話の付いたプロットはその話を真ん中の枠に、ほかは名前と本文を直すモーダルに開く */
  const openPlot = (plot: OverviewPlot, e: OpenModifiers) => {
    if (plot.episode_id !== null) {
      const episode = episodes.find((one) => one.id === plot.episode_id);
      if (episode && !inNewTab(e)) openEpisodePanel(episode);
      else leaveTo(`/tables/episode/${plot.episode_id}`, e);
      return;
    }
    if (inNewTab(e)) return openInNewTab(`/tables/plot/${plot.id}`);
    if (plotEdit?.id === plot.id || !closePlot()) return;
    const form = { name: plot.name, text: plot.text };
    setPlotEdit({ id: plot.id, start: plot.start, saved: form, form });
  };

  /** 話の列の空いた所を押したら、その時刻で選んだ作品に足す話を左の枠に出す */
  const onTrackClick = (e: MouseEvent<HTMLDivElement>) => {
    if (!scale || storyId === null || !closeEpisode()) return;
    setMessage(null);
    const day = snapDay(scale.fromY(e.clientY - e.currentTarget.getBoundingClientRect().top), scale.pxPerDay, calendar);
    setEpisodePanel({
      id: null,
      label: T.timeline.newEpisode,
      saved: null,
      draft: { start: formatStamp(fromDayNumber(day, calendar)), end: null, title: "", plot: "" },
    });
  };

  /** プロットの列の空いた所を押したら、その時刻に話の付かないプロットを足すモーダルを出す */
  const onPlotTrackClick = (e: MouseEvent<HTMLDivElement>) => {
    // 線のボタンを出しているときは、空いた所を押したらボタンを閉じるだけにする
    if (link) return setLink(null);
    if (!scale || storyId === null || !closePlot()) return;
    hide();
    setMessage(null);
    const day = snapDay(scale.fromY(e.clientY - e.currentTarget.getBoundingClientRect().top), scale.pxPerDay, calendar);
    const form = { name: "", text: "" };
    setPlotEdit({ id: null, start: formatStamp(fromDayNumber(day, calendar)), saved: form, form });
  };

  /** 別のページへ移る(Ctrl(⌘)を押しながらなら別タブで開き、書きかけは残る) */
  const leaveTo = (url: string, e?: OpenModifiers) => {
    if (!inNewTab(e)) {
      if (dirty && !window.confirm(T.overview.confirmDiscardEpisode)) return;
      if (plotDirty && !window.confirm(T.overview.confirmDiscardPlot)) return;
      if (pendingCount > 0 && !window.confirm(T.timeline.confirmDiscard(pendingCount))) return;
    }
    openPage(url, e);
  };

  /** 話の作品 */
  const storyOf = (id: number) => data?.episodes.find((episode) => episode.id === id)?.story_id ?? storyId!;

  /** 左の枠の話を保存する(足す話なら選んだ作品に足す)。直した話は変えた欄だけを渡し、時刻はどちらかを変えたら両方を渡す */
  const saveEpisode = async () => {
    if (!episodePanel || !draft || storyId === null || !canSave) return;
    const sent = draft;
    setSavingEpisode(true);
    setPanelError(null);
    setMessage(null);
    try {
      if (episodePanel.id === null) {
        const [created, fresh] = await trackSaving(
          addEpisode({ story_id: storyId }, sent, calendar).then(async (created) => [created, await reread()] as const),
        );
        invalidateOptions("episode");
        setData(fresh);
        const id = Number(created.record.id);
        const loaded = draftOf(created.record);
        const label = T.nameId(loaded.title, id);
        // 足したあとも同じ枠で続けて直せるよう、足した話を開いたことにする
        setEpisodePanel((p) => ({ id, label, saved: loaded, draft: p?.draft ?? loaded }));
        setMessage(T.overview.added(label));
      } else {
        const id = episodePanel.id;
        const fresh = await trackSaving(
          toStoryCalendar(
            {
              id,
              ...(titleChanged ? { title: sent.title } : {}),
              ...(plotChanged ? { plot_text: sent.plot } : {}),
              ...(timeChanged ? { start: sent.start, end: sent.end } : {}),
            },
            storyOf(id),
            calendar,
          )
            .then((form) => updateEpisodes([form]))
            .then(reread),
        );
        if (titleChanged) invalidateOptions("episode");
        setData(fresh);
        const label = T.nameId(sent.title, id);
        setEpisodePanel((p) => (p?.id === id ? { ...p, label, saved: sent } : p));
        setMessage(T.timeline.saved(label));
      }
    } catch (e) {
      setPanelError(e instanceof Error ? e.message : String(e));
    } finally {
      setSavingEpisode(false);
    }
  };

  /** プロットのモーダルの名前・本文を書く。足すプロットは押した時刻の一点で、選んだ章の作品に足す */
  const savePlot = async () => {
    if (!plotEdit || !canSavePlot || storyId === null) return;
    const { id, start, form, saved } = plotEdit;
    setSavingPlot(true);
    setPlotError(null);
    setMessage(null);
    try {
      const write =
        id === null
          ? toStoryCalendar({ story_id: storyId, name: form.name, text: form.text, start }, storyId, calendar).then(commitPlot)
          : commitPlot({
              id,
              ...(form.name !== saved.name ? { name: form.name } : {}),
              ...(form.text !== saved.text ? { text: form.text } : {}),
            });
      const fresh = await trackSaving(write.then(reread));
      invalidateOptions("plot");
      setData(fresh);
      const label = T.nameId(form.name, id);
      if (id === null) {
        setPlotEdit(null);
        // 軸は画面の高さまで伸びるので、章の期間の外も押せる。外に足したプロットは読み直しても出ないので、そう知らせる
        const day = dayOf(start, calendar) ?? 0;
        const outside = day < (dayOf(fresh.since, calendar) ?? -Infinity) || day > (dayOf(fresh.until, calendar) ?? Infinity);
        setMessage(outside ? T.overview.addedPlotOutside(fresh.since, fresh.until) : T.overview.added(form.name));
      } else {
        setPlotEdit((p) => (p?.id === id ? { ...p, saved: form } : p));
        setMessage(T.timeline.saved(label));
      }
    } catch (e) {
      setPlotError(e instanceof Error ? e.message : String(e));
    } finally {
      setSavingPlot(false);
    }
  };

  /** 話の付かないプロットを消す。子のプロットが残っていれば入口が止める */
  const removePlot = async (id: number) => {
    const label = T.nameId(plotEdit?.saved.name, id);
    if (!window.confirm(T.overview.confirmDeletePlot(label))) return;
    setSavingPlot(true);
    setPlotError(null);
    setMessage(null);
    try {
      const fresh = await trackSaving(deletePlot(id).then(reread));
      invalidateOptions("plot");
      setData(fresh);
      // 消したプロットに溜めてあった変更と、消したプロットを親にする溜めた結び直しは当てられないので外す
      setPending((p) => {
        const plots = new Map<number, PlotChange>();
        for (const [one, change] of p.plots) {
          if (one === id) continue;
          if (change.parent !== id) plots.set(one, change);
          else if (change.range) plots.set(one, { range: change.range });
        }
        return { ...p, plots };
      });
      setPlotEdit(null);
      setMessage(T.overview.deletedPlot(label));
    } catch (e) {
      setPlotError(e instanceof Error ? e.message : String(e));
    } finally {
      setSavingPlot(false);
    }
  };

  /** 話の時刻の変更を溜める */
  const stageEpisode = (id: number, range: TimeRange) =>
    setPending((p) => {
      const original = data?.episodes.find((one) => one.id === id);
      const episodes = new Map(p.episodes);
      if (original && sameRange(original, range)) episodes.delete(id);
      else episodes.set(id, range);
      return { ...p, episodes };
    });

  /** プロットの時刻・親の変更を溜める(前に溜めた分に重ねる) */
  const stagePlot = (id: number, change: PlotChange) =>
    setPending((p) => {
      const original = data?.plots.find((one) => one.id === id);
      const next = { ...p.plots.get(id), ...change };
      if (original && next.range && sameRange(original, next.range)) delete next.range;
      if (original && next.parent !== undefined && next.parent === original.parent_plot_id) delete next.parent;
      const plots = new Map(p.plots);
      if (next.range === undefined && next.parent === undefined) plots.delete(id);
      else plots.set(id, next);
      return { ...p, plots };
    });

  /** 溜めた変更を一つのトランザクションでまとめて書き、読んである期間を読み直す。時刻は行ごとにその作品(プロットはその行)の暦の桁に直す */
  const applyPending = async () => {
    if (pendingCount === 0 || applying) return;
    const sent = pending;
    setApplying(true);
    setError(null);
    setMessage(null);
    try {
      const fresh = await trackSaving(
        Promise.all([
          Promise.all(
            [...sent.episodes].map(([id, range]) =>
              toStoryCalendar({ id, start: range.start, end: range.end }, storyOf(id), calendar),
            ),
          ),
          Promise.all(
            [...sent.plots].map(([id, change]) =>
              convertForWrite(
                {
                  id,
                  ...(change.range ? { start: change.range.start, end: change.range.end } : {}),
                  ...(change.parent !== undefined ? { parent_plot_id: change.parent } : {}),
                },
                ["start", "end"],
                calendar,
                { table: "plot", id },
              ),
            ),
          ),
        ])
          .then(([episodeForms, plotForms]) => updateEpisodesAndPlots(episodeForms, plotForms))
          .then(reread),
      );
      // 読み直した値と溜めた分を外すのを同じ描画で替え、札が元の所へ一度戻って見えないようにする
      setData(fresh);
      setPending(NO_PENDING);
      setMessage(T.overview.applied(sent.episodes.size + sent.plots.size));
    } catch (e) {
      setError(T.timeline.applyFailed(e instanceof Error ? e.message : String(e)));
    } finally {
      setApplying(false);
    }
  };

  /** 丸点から引いた線を落とした先と結ぶ。右の点(out)からなら落とした先を子に、左の点(in)からなら落とした先を親にする */
  const stageWire = (plot: OverviewPlot, mode: DragMode, over: number) => {
    const [child, parent] = mode === "out" ? [over, plot.id] : [plot.id, over];
    stagePlot(child, { parent });
  };

  // プロットのモーダルを開いていればそれを、左の枠に書きかけがあればその話を、溜めた変更があればそれを保存する
  useSaveShortcut(() => {
    if (plotEdit) {
      if (canSavePlot) void savePlot();
    } else if (!selected) {
      if (canSave) void saveEpisode();
      if (pendingCount > 0) void applyPending();
    }
  });

  /** 縦に dy px 動かしたら、時刻 stamp が何日ずれるか(話のタイムラインと同じ刻みに丸める)。詰めた帯の上では一気に日が進む */
  const daysAt = (stamp: string, dy: number) => {
    const at = dayOf(stamp, calendar);
    if (!scale || scale.pxPerDay === 0 || at === null) return 0;
    const steps = dragSteps(view, calendar);
    return Math.round((scale.fromY(scale.toY(at) + dy) - at) * steps) / steps;
  };

  /** 掴んで動かしている札の、動かしたあとの時刻。動かしていない・別のプロットに重ねているなら null */
  const draggedRange = (range: TimeRange, d: Drag | null): TimeRange | null => {
    if (!d || isWire(d.mode) || d.over !== null || Math.abs(d.dy) <= DRAG_THRESHOLD) return null;
    const at = (stamp: string) => dayOf(stamp, calendar) ?? 0;
    const shift = (stamp: string, days: number) => shiftDays(stamp, days, calendar) ?? stamp;
    if (d.mode === "move") {
      const days = daysAt(range.start, d.dy);
      return days === 0 ? null : { start: shift(range.start, days), end: range.end && shift(range.end, days) };
    }
    if (d.mode === "start") {
      // 始まりは終わりを越えない。越えたら終わりの時刻の一点にする
      const end = range.end ?? range.start;
      const start = shift(range.start, daysAt(range.start, d.dy));
      return at(start) >= at(end) ? { start: end, end: null } : { start, end };
    }
    // 終わりは始まりより前にしない。始まりまで縮めたら一点にする
    const base = range.end ?? range.start;
    const end = shift(base, daysAt(base, d.dy));
    return at(end) <= at(range.start) ? { start: range.start, end: null } : { start: range.start, end };
  };

  /** プロットの子孫(読んである分) */
  const descendantsOf = (id: number) => {
    const found = new Set<number>();
    const walk = (at: number) => {
      for (const plot of shown?.plots ?? [])
        if (plot.parent_plot_id === at && !found.has(plot.id)) {
          found.add(plot.id);
          walk(plot.id);
        }
    };
    walk(id);
    return found;
  };

  /** プロットの祖先(読んである分) */
  const ancestorsOf = (id: number) => {
    const found = new Set<number>();
    for (let at = shown?.plots.find((one) => one.id === id); at?.parent_plot_id != null && !found.has(at.parent_plot_id); ) {
      found.add(at.parent_plot_id);
      at = shown?.plots.find((one) => one.id === at!.parent_plot_id);
    }
    return found;
  };

  /** 指の下のプロットの札。blocked(結ぶと親子が輪になるプロット)は除く */
  const plotUnder = (x: number, y: number, blocked: Set<number>): number | null => {
    const card = document
      .elementsFromPoint(x, y)
      .map((el) => el.closest<HTMLElement>(".overview-plots .timeline-item[data-id]"))
      .find((el) => el && !blocked.has(Number(el.dataset.id)));
    return card ? Number(card.dataset.id) : null;
  };

  /**
   * 札を掴む。上端・下端の帯(data-edge)を掴んだら期間を、プロットの左右の丸点(data-port)を掴んだら親子の線を、
   * それ以外は札ごと時刻を動かす。子にするプロットに、その子孫は親として結べない
   */
  const onItemDown = (e: PointerEvent<HTMLDivElement>, kind: Drag["kind"], id: number) => {
    if (e.button !== 0 || applying) return;
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    hide();
    setLink(null);
    const { edge, port } = (e.target as HTMLElement).dataset;
    const mode: DragMode =
      edge === "start" || edge === "end" ? edge : port === "out" || port === "in" ? port : "move";
    const blocked =
      kind !== "plot"
        ? new Set<number>()
        : mode === "move" || mode === "in"
          ? new Set([id, ...descendantsOf(id)])
          : mode === "out"
            ? new Set([id, ...ancestorsOf(id)])
            : new Set<number>();
    setDrag({ kind, id, mode, startX: e.clientX, startY: e.clientY, dx: 0, dy: 0, over: null, blocked });
  };

  const onItemMove = (e: PointerEvent<HTMLDivElement>) => {
    if (!drag) return;
    const moved = Math.abs(e.clientX - drag.startX) > DRAG_THRESHOLD || Math.abs(e.clientY - drag.startY) > DRAG_THRESHOLD;
    setDrag({
      ...drag,
      dx: e.clientX - drag.startX,
      dy: e.clientY - drag.startY,
      over:
        drag.kind === "plot" && (drag.mode === "move" || isWire(drag.mode)) && moved
          ? plotUnder(e.clientX, e.clientY, drag.blocked)
          : null,
    });
  };

  /**
   * 札を離す。動かさずに離したら開き、プロットの札に重ねたらその子にし(時刻は動かさない)、それ以外は動かした時刻にする。
   * 丸点から引いた線は、プロットの札の上で離したときだけ結ぶ。話の付いたプロットの時刻は話に従うので、動かしても変えない。
   * どれも溜めるだけで、書くのは保存のボタンを押したとき
   */
  const onItemUp = (e: PointerEvent<HTMLDivElement>) => {
    if (!drag) return;
    const d = { ...drag, dx: e.clientX - drag.startX, dy: e.clientY - drag.startY };
    setDrag(null);
    const episode = d.kind === "episode" ? shown?.episodes.find((one) => one.id === d.id) : undefined;
    const plot = d.kind === "plot" ? shown?.plots.find((one) => one.id === d.id) : undefined;
    if (isWire(d.mode)) {
      if (plot && d.over !== null) stageWire(plot, d.mode, d.over);
      return;
    }
    if (Math.abs(d.dx) <= DRAG_THRESHOLD && Math.abs(d.dy) <= DRAG_THRESHOLD) {
      // Ctrl(⌘)を押しながらなら、行のページを別タブで開く
      // フォーカスでは話のページへ、見取り図では真ん中の枠に開く
      if (episode) {
        if (focus || inNewTab(e)) leaveTo(`/tables/episode/${episode.id}`, e);
        else openEpisodePanel(episode);
      } else if (plot) openPlot(plot, e);
      return;
    }
    if (plot && d.over !== null) {
      stagePlot(plot.id, { parent: d.over });
      return;
    }
    const item = episode ?? (plot?.episode_id === null ? plot : undefined);
    const range = item && draggedRange({ start: item.start, end: item.end }, d);
    if (!range || sameRange(range, item)) return;
    if (episode) stageEpisode(episode.id, range);
    else if (plot) stagePlot(plot.id, { range });
  };

  /** 札を掴んでいるあいだ、札を動かしたあとの時刻の所に描く。返すのは上端・高さと、動かしたあとの時刻 */
  const dragPreview = (kind: Drag["kind"], id: number, range: TimeRange) => {
    if (!scale || drag?.kind !== kind || drag.id !== id) return null;
    const moved = draggedRange(range, drag);
    if (!moved) return null;
    const y = scale.toY(dayOf(moved.start, calendar) ?? 0);
    const end = dayOf(moved.end, calendar);
    return { y, height: Math.max(ITEM_HEIGHT, end === null ? 0 : scale.toY(end) - y), range: moved };
  };

  /** 札の上端・下端の掴む所 */
  const edges = (
    <>
      <span className="overview-edge start" data-edge="start" />
      <span className="overview-edge end" data-edge="end" />
    </>
  );

  const eventLines = (event: OverviewEvent) => [
    T.nameId(event.name, event.id),
    T.span(event.start, event.end) || event.start,
    event.location_name ?? "",
    T.overview.size(event.size.total),
    event.character_ids.map((id) => names.get(id)).join(", "),
  ];
  const plotLines = (plot: OverviewPlot) => [
    T.span(plot.start, plot.end) || plot.start,
    storyLabel(plot.story_id),
    plot.location_name ?? "",
    plot.character_ids.map((id) => names.get(id)).join(", "),
  ];
  /** 吹き出しと押したときのモーダルに出す、時刻・作品 */
  const detailLines = (episode: OverviewEpisode) => [
    T.span(episode.start, episode.end) || episode.start,
    storyLabel(episode.story_id),
  ];

  const renderEpisodes = () => (
    <div className="timeline-track" style={{ width: episodeWidth, height: scale?.height }} onClick={onTrackClick}>
      {episodePack.placed.map(({ episode, y, height, lane }) => {
        const preview = dragPreview("episode", episode.id, episode);
        const className = [
          "timeline-item",
          episode.end ? "" : "point",
          episode.in_story ? "" : "overview-other",
          episodePanel?.id === episode.id ? "selected" : "",
          drag?.kind === "episode" && drag.id === episode.id ? "dragging" : "",
          pending.episodes.has(episode.id) ? "changed" : "",
          applying && pending.episodes.has(episode.id) ? "saving" : "",
        ].join(" ");
        return (
          <div
            key={episode.id}
            className={className}
            style={{
              left: lane * EPISODE_LANE_WIDTH + 2,
              top: preview?.y ?? y,
              width: EPISODE_LANE_WIDTH - 4,
              height: preview?.height ?? height,
            }}
            onPointerDown={(e) => onItemDown(e, "episode", episode.id)}
            onPointerMove={onItemMove}
            onPointerUp={onItemUp}
            onPointerCancel={() => setDrag(null)}
            onClick={(e) => e.stopPropagation()}
            onMouseMove={(e) => !drag && show(e, [episode.title ?? `#${episode.id}`, ...detailLines(episode)])}
            onMouseLeave={hide}
          >
            {edges}
            <span className="timeline-text">
              <span className="overview-id">ep{episode.id}</span>
              {episode.title ?? `#${episode.id}`}
              {preview && <span className="timeline-target"> → {T.span(preview.range.start, preview.range.end) || preview.range.start}</span>}
            </span>
          </div>
        );
      })}
    </div>
  );

  /** 札の置き場所(筋と上端・高さ)。上下を TREE_MARGIN ずつ空ける */
  const cardStyle = (lane: number, y: number, height: number): CSSProperties => ({
    left: laneLeft(lane),
    top: y + TREE_MARGIN,
    width: TREE_LANE_WIDTH - 2 * TREE_LANE_PAD,
    height: height - 2 * TREE_MARGIN,
  });

  /**
   * プロットの列(緑)。親子の線を引き、札の左右の丸点から線を引いて親子を結び、線を押して外す。
   * 話の付かないプロットは札ごと・上端・下端を動かして時刻を変え、押すと名前と本文を直す。話の付いたプロットは押すと話を開く
   */
  const renderPlots = () => {
    const { placed, lanes } = plotPack;
    const byId = new Map(placed.map((one) => [one.item.id, one]));
    const links = treeLinks(placed, (plot) => plot.parent_plot_id);
    // 丸点から引いている線。重ねた札があれば、結んだときに線が付く側の丸点まで引く
    const wiring = drag?.kind === "plot" && isWire(drag.mode) ? drag : null;
    const wireFrom = wiring ? byId.get(wiring.id) : undefined;
    const wire = (() => {
      if (!wiring || !wireFrom || Math.hypot(wiring.dx, wiring.dy) <= DRAG_THRESHOLD) return null;
      const out = wiring.mode === "out";
      const [x1, y1] = [out ? laneRight(wireFrom.lane) : laneLeft(wireFrom.lane), wireFrom.y + ITEM_HEIGHT / 2];
      const target = wiring.over === null ? undefined : byId.get(wiring.over);
      const [x2, y2] = target
        ? [out ? laneLeft(target.lane) : laneRight(target.lane), target.y + ITEM_HEIGHT / 2]
        : [x1 + wiring.dx, y1 + wiring.dy];
      return { d: `M ${x1} ${y1} L ${x2} ${y2}`, target };
    })();
    // 左右の丸点。札の上から ITEM_HEIGHT / 2 の高さ(親子の線が付く高さ)に置く
    const portTop = ITEM_HEIGHT / 2 - TREE_MARGIN - 1;
    const ports = (
      <>
        <span className="overview-port in" data-port="in" style={{ top: portTop }} />
        <span className="overview-port out" data-port="out" style={{ top: portTop }} />
      </>
    );
    const nameOf = (id: number) => byId.get(id)?.item.name || `#${id}`;
    return (
      <div
        className={`timeline-track overview-tree overview-plots ${wiring ? "wiring" : ""}`}
        style={{ width: lanes * TREE_LANE_WIDTH, height: scale?.height }}
        onClick={onPlotTrackClick}
      >
        {/* 線を押すと、親子を外すボタンを出す。細い線でも押せるよう、透明の太い線を重ねる */}
        <svg className="overview-links" width={lanes * TREE_LANE_WIDTH} height={scale?.height ?? 0}>
          {links.map((one) => (
            <g
              key={one.key}
              className={link?.parent === one.parent && link.child === one.child ? "picked" : ""}
              onClick={(e) => {
                e.stopPropagation();
                hide();
                const box = e.currentTarget.ownerSVGElement?.getBoundingClientRect();
                if (box) setLink({ parent: one.parent, child: one.child, x: e.clientX - box.left, y: e.clientY - box.top });
              }}
            >
              <path className="overview-link-hit" d={one.d} />
              <path className="overview-link" d={one.d} />
            </g>
          ))}
          {wire && <path className={`overview-wire ${wire.target ? "ready" : ""}`} d={wire.d} />}
        </svg>
        {link && (
          <div className="overview-link-menu" style={{ left: link.x, top: link.y }} onClick={(e) => e.stopPropagation()}>
            <span className="hint">{T.overview.linkOf(nameOf(link.parent), nameOf(link.child))}</span>
            <button
              type="button"
              className="danger"
              onClick={() => {
                setLink(null);
                stagePlot(link.child, { parent: null });
              }}
            >
              {T.overview.unlink}
            </button>
            <button type="button" className="ghost" title={T.close} onClick={() => setLink(null)}>
              ×
            </button>
          </div>
        )}
        {placed.map(({ item: plot, y, height, lane }) => {
          const movable = plot.episode_id === null;
          const preview = movable ? dragPreview("plot", plot.id, plot) : null;
          const dragging = drag?.kind === "plot" && drag.id === plot.id;
          return (
            <div
              key={plot.id}
              data-id={plot.id}
              className={[
                "timeline-item",
                "overview-plot",
                plot.end ? "" : "point",
                plot.in_story ? "" : "overview-other-plot",
                plotEdit?.id === plot.id ? "selected" : "",
                episodePanel?.id != null && plot.episode_id === episodePanel.id ? "linked" : "",
                dragging ? "dragging" : "",
                drag?.over === plot.id ? "drop-target" : "",
                pending.plots.has(plot.id) ? "changed" : "",
                applying && pending.plots.has(plot.id) ? "saving" : "",
              ].join(" ")}
              style={cardStyle(lane, preview?.y ?? y, preview?.height ?? height)}
              onPointerDown={(e) => onItemDown(e, "plot", plot.id)}
              onPointerMove={onItemMove}
              onPointerUp={onItemUp}
              onPointerCancel={() => setDrag(null)}
              // 下の列へ届くと、プロットを足すモーダルが出てしまう
              onClick={(e) => e.stopPropagation()}
              onMouseMove={(e) => !drag && show(e, [T.nameId(plot.name, plot.id), ...plotLines(plot)])}
              onMouseLeave={hide}
            >
              {movable && edges}
              {ports}
              <span className="timeline-text">
                <span className="overview-id">{plot.episode_id !== null ? `ep${plot.episode_id}` : `pl${plot.id}`}</span>
                {plot.name}
                {preview && <span className="timeline-target"> → {T.span(preview.range.start, preview.range.end) || preview.range.start}</span>}
                {dragging && drag.over !== null && (
                  <span className="timeline-target">
                    {" "}
                    → {(drag.mode === "out" ? T.overview.parentOf : T.overview.childOf)(nameOf(drag.over))}
                  </span>
                )}
              </span>
            </div>
          );
        })}
      </div>
    );
  };

  /** 出来事の列(灰)。人物モードが作った出来事を読むだけで、親子の線も引くだけ。押すと詳細を出す */
  const renderEvents = () => {
    const { placed, lanes } = eventPack;
    const links = treeLinks(placed, (event) => event.parent_event_id);
    return (
      <div className="timeline-track overview-tree overview-events" style={{ width: lanes * TREE_LANE_WIDTH, height: scale?.height }}>
        <svg className="overview-links" width={lanes * TREE_LANE_WIDTH} height={scale?.height ?? 0}>
          {links.map((one) => (
            <path key={one.key} className="overview-link" d={one.d} />
          ))}
        </svg>
        {placed.map(({ item: event, y, height, lane }) => (
          <div
            key={event.id}
            className={[
              "timeline-item",
              "overview-event",
              event.end ? "" : "point",
              selected?.id === event.id ? "selected" : "",
              linkedEventIds.has(event.id) ? "linked" : "",
            ].join(" ")}
            style={cardStyle(lane, y, height)}
            onClick={(e) => {
              if (inNewTab(e)) openInNewTab(`/tables/event/${event.id}`);
              else setSelected(event);
            }}
            onMouseMove={(e) =>
              show(e, parentIds.has(event.id) ? [T.overview.arc, ...eventLines(event)] : eventLines(event))
            }
            onMouseLeave={hide}
          >
            <span className="timeline-text">
              <span className="overview-id">ev{event.id}</span>
              {event.name}
            </span>
          </div>
        ))}
      </div>
    );
  };

  /** 出来事のページへ移る(フォーカスの一覧・長い出来事の一覧) */
  const openEventPage = (event: OverviewEvent, e: OpenModifiers) => leaveTo(`/tables/event/${event.id}`, e);

  // 見取り図のプロットと出来事の列。画面より長い出来事があれば、その一覧を出来事の札の左の列に置く
  const sideColumns = [
    {
      width: plotPack.lanes * TREE_LANE_WIDTH,
      label: overviewOpen ? T.overview.plotsOn(columnPlots.length) : T.overview.plots,
    },
    ...(wideEvents.length > 0 ? [{ width: WIDE_LIST_WIDTH, label: T.overview.wideEvents(wideEvents.length) }] : []),
    {
      width: eventPack.lanes * TREE_LANE_WIDTH,
      label: overviewOpen ? T.overview.focusEventsOn(columnEvents.length) : T.overview.events,
    },
  ];

  /** 見取り図のプロットの列と出来事の列(画面より長い出来事の一覧と、札)。一覧は画面の高さに貼り付き、札とは別にスクロールする */
  const renderSideColumns = () => (
    <>
      <div className="timeline-col">{renderPlots()}</div>
      {wideEvents.length > 0 && (
        <div className="timeline-col">
          <div className="overview-wide-list" style={{ width: WIDE_LIST_WIDTH, height: box.viewport }}>
            <EventDigestList
              events={wideEvents}
              selectedId={selected?.id ?? null}
              onOpen={openEventPage}
            />
          </div>
        </div>
      )}
      <div className="timeline-col">{renderEvents()}</div>
    </>
  );

  const columns = [
    "var(--timeline-axis)",
    `${episodeWidth}px`,
    ...(split ? [] : sideColumns.map((c) => `${c.width}px`)),
  ];

  /** 押した出来事のモーダル。出来事は人物モードが作るので、この画面では読むだけ */
  const renderEvent = (event: OverviewEvent) => (
    <Modal
      title={T.nameId(event.name, event.id)}
      onClose={() => setSelected(null)}
      actions={
        <>
          <span className="spacer" />
          <button type="button" onClick={() => setSelected(null)}>
            {T.close}
          </button>
          <button type="button" onClick={(e) => leaveTo(`/tables/event/${event.id}`, e)}>
            {T.openRecord}
          </button>
        </>
      }
    >
      <div className="timeline-sheet">
        {[
          T.span(event.start, event.end) || event.start,
          event.parent_event_id !== null &&
            T.eventTimeline.parent(
              T.nameId(data?.events.find((one) => one.id === event.parent_event_id)?.name, event.parent_event_id),
            ),
          event.location_name,
          T.eventTimeline.importanceLine(event.importance),
          event.character_ids.length > 0 &&
            `${T.overview.participants}: ${event.character_ids.map((id) => names.get(id)).join(", ")}`,
          event.hidden && T.overview.hidden,
        ]
          .filter(Boolean)
          .join("\n")}
      </div>
      {event.text && <div className="timeline-sheet">{event.text}</div>}
    </Modal>
  );

  /** 三分割の真ん中の、話を足す・直す枠。話を開いていなければ、フォーカスでは足し方の案内を出す(見取り図では三分割をやめる) */
  const renderPanel = () => {
    if (!episodePanel) return focus ? <EpisodePanelHint /> : null;
    return (
      <EpisodePanel
        panel={episodePanel}
        storyName={data?.story_name ?? T.nameId(null, storyId)}
        error={panelError}
        saving={savingEpisode}
        canSave={canSave}
        onChange={(next) => setEpisodePanel((p) => (p ? { ...p, draft: next } : p))}
        onSave={() => void saveEpisode()}
        onClose={closeEpisode}
        onOpenPage={(e) =>
          episodePanel.id === null
            ? leaveTo(newEpisodeUrl({ story_id: storyId }, episodePanel.draft), e)
            : leaveTo(`/tables/episode/${episodePanel.id}`, e)
        }
      />
    );
  };

  /** プロットのモーダル。足すプロットは押した時刻だけを出す */
  const renderPlot = (edit: PlotEdit) => {
    const plot = edit.id === null ? undefined : shown?.plots.find((one) => one.id === edit.id);
    return (
      <PlotModal
        edit={edit}
        lines={plot ? plotLines(plot) : [edit.start, data?.story_name ?? ""]}
        error={plotError}
        saving={savingPlot}
        canSave={canSavePlot}
        onChange={(form) => setPlotEdit((p) => (p ? { ...p, form } : p))}
        onSave={() => void savePlot()}
        onDelete={() => edit.id !== null && void removePlot(edit.id)}
        onClose={closePlot}
        onOpenPage={(e) => leaveTo(`/tables/plot/${edit.id}`, e)}
      />
    );
  };

  const content = (
    <div className="page-fill timeline-page overview-page">
      <PageTitle kind={T.overview.title} record={data?.story_name ?? null} />
      <div className="toolbar">
        <h1 style={{ margin: 0 }}>{T.overview.title}</h1>
        <PageHelp page={T.overview.title} help={T.help.overview} />
        <div className="hint timeline-filter">
          {T.overview.story}
          <ReferenceSelect
            table="story"
            value={storyId}
            nullable
            onChange={(value) => {
              if (!closeEpisode() || !closePlot() || !discardPending()) return;
              setSelected(null);
              setMessage(null);
              navigate({ story_id: value });
            }}
            title={T.overview.story}
          />
        </div>
        <div className="hint timeline-filter" role="group" aria-label={T.overview.mode}>
          <button type="button" className={focus ? "" : "primary"} aria-pressed={!focus} onClick={() => focus && changeFocus(false)}>
            {T.overview.title}
          </button>
          <button type="button" className={focus ? "primary" : ""} aria-pressed={focus} onClick={() => !focus && changeFocus(true)}>
            {T.overview.focus}
          </button>
        </div>
        <div className="hint timeline-filter">
          {T.timeline.scale}
          <button
            type="button"
            onClick={() => zoomIn && changeView(zoomIn)}
            disabled={focus || !zoomIn}
            title={focus ? T.overview.focusScale : T.timeline.zoomIn}
          >
            −
          </button>
          <span className="timeline-zoom">{T.timeline.zoom(view)}</span>
          <button
            type="button"
            onClick={() => zoomOut && changeView(zoomOut)}
            disabled={focus}
            title={focus ? T.overview.focusScale : T.timeline.zoomOut}
          >
            +
          </button>
        </div>
        <label className="hint timeline-filter">
          <input type="checkbox" checked={view.squeeze} onChange={(e) => changeView({ squeeze: e.target.checked })} />
          {T.timeline.squeeze}
        </label>
        <label className="hint timeline-filter">
          {T.overview.origin}
          <select value={filter.origin} onChange={(e) => changeFilter({ origin: e.target.value as Filter["origin"] })}>
            <option value="all">{T.overview.originAll}</option>
            <option value="ai">{T.overview.originAi}</option>
            <option value="user">{T.overview.originUser}</option>
          </select>
        </label>
        <label className="hint timeline-filter">
          {T.overview.minSize}
          <input
            type="number"
            min={0}
            max={20}
            value={filter.minSize}
            style={{ width: "3.5rem" }}
            onChange={(e) => changeFilter({ minSize: Math.max(0, Number(e.target.value) || 0) })}
          />
        </label>
      </div>
      {data && (
        <div className="status info overview-status">
          {T.overview.period(data.since, data.until)} · {T.overview.counts(plots.length, events.length)} ·{" "}
          {focus ? T.overview.focusLegend : T.overview.legend}
        </div>
      )}
      {error && <div className="status error">{error}</div>}
      {message && !error && <div className="status ok">{message}</div>}
      {storyId === null ? (
        <div className="status info">{T.overview.pickStory}</div>
      ) : !data || !scope ? (
        !error && <div className="status info">{T.loading}</div>
      ) : (
        <div className={`overview-split ${split ? "focus" : ""}`}>
        <div
          className="timeline overview"
          style={{ "--timeline-head": `${box.head}px` } as CSSProperties}
        >
          <div className="timeline-scroll" ref={scrollBoxRef} onScroll={onScroll}>
            <div className="timeline-head" style={{ gridTemplateColumns: columns.join(" ") }}>
              <div className="timeline-corner" />
              <div className="timeline-label">{T.overview.episodes}</div>
              {!split &&
                sideColumns.map((c) => (
                  <div key={c.label} className="timeline-label">
                    {c.label}
                  </div>
                ))}
            </div>
            <div className="timeline-body">
              <TimelineLines scale={scale} ticks={ticks}>
                {/* 真ん中の枠で開いた話の期間を、話の列に帯で示す(右のプロット・出来事の列には引かない) */}
                {scale && period && (
                  <div
                    className="overview-period"
                    style={{
                      top: scale.toY(period.from),
                      height: Math.max(2, scale.toY(period.to) - scale.toY(period.from)),
                    }}
                  />
                )}
              </TimelineLines>
              <TimelineAxis
                scale={scale}
                ticks={ticks}
                calendar={calendar}
                gapTitle={T.overview.gap}
                showTip={show}
                hideTip={hide}
              />
              <div className="timeline-col">{renderEpisodes()}</div>
              {!split && renderSideColumns()}
            </div>
          </div>
        </div>
        {split && renderPanel()}
        {focus && (
          <FocusEventList
            events={focusEvents}
            inPeriod={period !== null}
            selectedId={selected?.id ?? null}
            onOpen={openEventPage}
          />
        )}
        {overviewOpen && (
          <EventPane
            paneRef={linked.attach}
            onPaneScroll={linked.onPaneScroll}
            scale={scale}
            ticks={ticks}
            head={box.head}
            columns={sideColumns}
          >
            {renderSideColumns()}
          </EventPane>
        )}
        </div>
      )}
      {/* 溜めた変更があるあいだだけ、画面の下の真ん中に浮かべる。表の並びを押し下げず、スクロールしても見えたままにする */}
      {pendingCount > 0 && (
        <div className="overview-pending" role="status">
          <span>{T.overview.pending(pendingCount)}</span>
          <button type="button" disabled={applying} onClick={discardPending}>
            {T.overview.discard}
          </button>
          <button type="button" className="primary" disabled={applying} onClick={() => void applyPending()}>
            {T.overview.save(pendingCount)}
          </button>
        </div>
      )}
      {selected && renderEvent(selected)}
      {plotEdit && renderPlot(plotEdit)}
      <Tooltip tip={tip} />
    </div>
  );
  // 時刻の欄(左の枠・プロットを足すモーダル)も、軸と同じ暦で数える
  return <CalendarProvider calendar={calendar}>{content}</CalendarProvider>;
}
