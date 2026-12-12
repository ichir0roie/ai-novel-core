"use client";

import { useSearchParams } from "next/navigation";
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
import Modal from "@/components/Modal";
import PlotPanel, { plotFormDirty, type PlotEdit } from "@/components/PlotPanel";
import { TimelineAxis, TimelineLines } from "@/components/TimelineAxis";
import ReferenceSelect, { invalidateOptions, useOptions } from "@/components/ReferenceSelect";
import Tooltip, { useTooltip } from "@/components/Tooltip";
import {
  getOverview,
  commitPlots,
  createRecord,
  commitPlot,
  deletePlot,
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
import { useRecentChapter } from "@/lib/recentChapter";
import { cardUnder, useReplaceQuery, useScrollBox, useWarnBeforeUnload } from "@/lib/timelinePage";

// 縮尺と詰め方・絞り込みを覚えておく localStorage のキー。話のタイムラインとは別に覚える
const VIEW_STORAGE_KEY = "overview-view";
// 長期の列に入った札を札の列へ戻すまでの遊び(px)。横のスクロールバーの太さより広くとる
const LONG_SLACK = 40;
const FILTER_STORAGE_KEY = "overview-filter";
// 札の列の筋の幅と、筋の左右の余白(px)。札は筋の幅から余白を引いた幅で、余白に親子を結ぶ線を通す
const TREE_LANE_WIDTH = 150;
const TREE_LANE_PAD = 8;
// 根を左から並べる順の重み。プロットを左に寄せ、単独の出来事は重視度(1〜10)の順に右へ置く
const ROOT_RANK = 100;
// 札を描くとき上下に空ける幅(px)。続けて置いた札どうしが接して見えないようにし、その間に親子の線を通せるようにする
const TREE_MARGIN = 2;

// origin と groupId(その群れを結んだプロットだけ)はプロットを、minSize は出来事を絞る。
// groupId は章ごとに選び直すので覚えない(別の章で開くと、何も出ないまま絞られて見える)
type Filter = { origin: "all" | "ai" | "user"; minSize: number; groupId: number | null };
const DEFAULT_FILTER: Filter = { origin: "all", minSize: 0, groupId: null };

function savedFilter(): Filter {
  try {
    const saved = JSON.parse(localStorage.getItem(FILTER_STORAGE_KEY) ?? "null");
    return {
      origin: saved?.origin === "ai" || saved?.origin === "user" ? saved.origin : "all",
      minSize: Number.isFinite(saved?.minSize) ? Number(saved.minSize) : 0,
      groupId: null,
    };
  } catch {
    return DEFAULT_FILTER;
  }
}

type TimeRange = { start: string; end: string | null };
// 軸に並べる期間(日)。章の話・プロットの期間で、溜めた変更で章の話・プロットをその外へ動かしたら、そこまで広げる
type Bounds = { from: number; to: number };
// 掴んだ札。mode は、move が札ごと動かす、start・end が上端・下端を動かして期間を変える。
// out・in はプロットの札の右・左の丸点から線を引く(out は落とした先を子に、in は落とした先を親にする。札は動かさない)。
// over は重ねた先のプロット、blocked は重ねても結べないプロット(結ぶと親子が輪になる)。
// long は長期の列の行を掴んだとき。行は時刻を動かさず、重ねた先と結ぶだけにする。
// from・to は丸点から引く線の両端(画面の座標)。to は重ねた先の、結んだときに線が付く側の丸点(重ねていなければ null)
type DragMode = "move" | "start" | "end" | "out" | "in";
type Point = { x: number; y: number };
type Drag = {
  id: number;
  mode: DragMode;
  long: boolean;
  startX: number;
  startY: number;
  dx: number;
  dy: number;
  over: number | null;
  blocked: Set<number>;
  from: Point;
  to: Point | null;
};
const centerOf = (el: Element | null | undefined): Point | null => {
  const box = el?.getBoundingClientRect();
  return box ? { x: box.left + box.width / 2, y: box.top + box.height / 2 } : null;
};
const isWire = (mode: DragMode) => mode === "out" || mode === "in";
// 丸点から空いた所へ引いた線で足すプロットの親子。as が child なら足すプロットを plot の子に、parent なら plot の親にする
type NewLink = { plot: number; as: "child" | "parent" };
type OverviewPlotEdit = PlotEdit & { link?: NewLink };
// 押した親子の線と、押した所(プロットの列の中の位置)
type PickedLink = { parent: number; child: number; x: number; y: number };
// 溜めた変更。札を動かす・親子を結ぶ・外すたびには書かず、ここに溜めて保存のボタンでまとめて書く。
// 値は変えたあとの値で、db の値に戻したら外す。parents は親のプロットをまるごと置き換えた値(undefined なら変えていない)。
// 話の題・時刻は話のプロットが持つので、話の付いたプロットを動かせば話の時刻も変わる
type PlotChange = { range?: TimeRange; parents?: number[] };
const sameIds = (a: number[], b: number[]) => a.length === b.length && a.every((id, i) => id === b[i]);
type Pending = Map<number, PlotChange>;
const NO_PENDING: Pending = new Map();
const sameRange = (a: TimeRange, b: TimeRange) => a.start === b.start && a.end === b.end;

/** 時刻を軸の期間の中に切り詰めた始まりと終わり(日)。期間をはみ出す章の外の話・プロット・出来事は、期間の端までを描く */
function clipped(start: unknown, end: unknown, bounds: Bounds, calendar: Calendar | null) {
  const clamp = (day: number) => Math.min(Math.max(day, bounds.from), bounds.to);
  const last = dayOf(end, calendar);
  return { start: clamp(dayOf(start, calendar) ?? 0), end: last === null ? null : clamp(last) };
}

/**
 * 話を書く欄を、話の作品の暦の桁に直す。見取り図はどの話も選んだ章の暦で出すが、
 * 入口は話ごとにその作品の暦で時刻を読む(同じ時期のほかの作品が別の暦を持つとき)
 */
function toStoryCalendar(form: Rec, storyId: number, calendar: Calendar | null): Promise<Rec> {
  return convertForWrite(form, ["start", "end"], calendar, { story_id: storyId });
}

// 札。プロット(話の付いたプロットは、本文があれば黄、投稿していれば青)と出来事を一つの列に、親の右に子を置いて並べる。key は種類と id(`pl12`・`ev9`)
type Card = { key: string; start: string; end: string | null };
type Node = (Card & { kind: "plot"; item: OverviewPlot }) | (Card & { kind: "event"; item: OverviewEvent });
const plotKey = (id: number) => `pl${id}`;
const eventKey = (id: number) => `ev${id}`;
// プロットの札の文字の行の高さ(px。`.overview-tree .timeline-item` の line-height)と、文字を置ける幅(札の幅から左右の余白と枠を引く)
const LINE_PX = 16;
const TEXT_WIDTH = TREE_LANE_WIDTH - 2 * TREE_LANE_PAD - 2 * 6 - 2;

let measuring: CanvasRenderingContext2D | null = null;
/** 札の文字の幅(px)。`mono` は id の字(`.overview-id`)。画面の外(サーバーで組むとき)は字数から見積もる */
function textWidth(text: string, mono: boolean): number {
  if (typeof document === "undefined") return text.length * (mono ? 6.5 : 12.8);
  measuring ??= document.createElement("canvas").getContext("2d");
  if (!measuring) return text.length * (mono ? 6.5 : 12.8);
  const style = getComputedStyle(document.body);
  measuring.font = mono ? `10.9px ${style.getPropertyValue("--mono")}` : `12.8px ${style.fontFamily}`;
  return measuring.measureText(text).width;
}

/**
 * 札の最低の高さ(px)。プロットの名前は省かずに折り返すので、id と名前が占める行の数だけ高くする。
 * 話とプロットは一対一で、話の題はプロットの名前なので、話の付いたプロットも札の色を変えるだけで話の行は足さない
 */
function minHeightOf(plot: OverviewPlot): number {
  const lines = Math.max(1, Math.ceil((textWidth(`pl${plot.id} `, true) + textWidth(plot.name, false)) / TEXT_WIDTH));
  // 二行目からは、一点の札の太い上の枠の分も空ける
  return lines === 1 ? ITEM_HEIGHT : ITEM_HEIGHT + (lines - 1) * LINE_PX + 4;
}
const nodeMinHeight = (node: Node) => (node.kind === "plot" ? minHeightOf(node.item) : ITEM_HEIGHT);
type PlacedCard<T extends Card> = { item: T; y: number; height: number; lane: number };
// 札が取る上端・下端(px)。終わりと次の始まりが同じ時刻の札は、同じ筋に隙間なく続けて置く(描くときに上下を TREE_MARGIN ずつ空ける)
type Cell<T extends Card> = { item: T; lane: number; top: number; bottom: number };
type Tree<T extends Card> = { placed: PlacedCard<T>[]; lanes: number };

type Slot = { lane: number; top: number; bottom: number };
const collides = (a: Slot[], b: Slot[]) =>
  a.some((x) => b.some((y) => x.lane === y.lane && x.top < y.bottom && y.top < x.bottom));
const shiftCells = <C extends Slot>(cells: C[], by: number) => cells.map((cell) => ({ ...cell, lane: cell.lane + by }));

/**
 * 札を筋に振り分ける。親子のある札は家族(根と子孫)を一かたまりで組み、子は親のすぐ右の筋に置く。
 * 子の筋がすでに埋まっていれば、子の下の家族ごと右へずらし、親子が必ず隣り合うようにする。
 * 家族と親子の無い札(札一枚の家族)を、根の rank の大きい順(同じなら時刻の早い順)に、空いた一番左の筋から置く。
 * 家族の中の子も同じ順に組むので、rank の大きい札ほど左に寄る。家族の札が並んでいるあいだは、
 * その左端から右端までの筋を家族のものとし、ほかの家族・札を間に挟まない。時期が重ならなければ左端の筋に戻る
 */
function packTree<T extends Card>(
  items: T[],
  parentOf: (item: T) => string | null,
  rank: (item: T) => number,
  minHeight: (item: T) => number,
  scale: Scale,
  bounds: Bounds,
  calendar: Calendar | null,
): Tree<T> {
  const startOf = (item: T) => dayOf(item.start, calendar) ?? 0;
  const timed = items
    .filter((item) => dayOf(item.start, calendar) !== null)
    .sort((a, b) => rank(b) - rank(a) || startOf(a) - startOf(b) || a.key.localeCompare(b.key));
  const ids = new Set(timed.map((item) => item.key));
  const children = new Map<string, T[]>();
  for (const item of timed) {
    const parent = parentOf(item);
    if (parent != null && ids.has(parent)) children.set(parent, [...(children.get(parent) ?? []), item]);
  }
  const isRoot = (item: T) => {
    const parent = parentOf(item);
    return parent == null || !ids.has(parent);
  };
  const seen = new Set<string>();
  /** 根を筋 0 に置いた家族の札。子の家族は、組み終えた札と重ならない一番左(親の右の筋から)へずらして足す */
  const family = (item: T): Cell<T>[] => {
    seen.add(item.key);
    const { start, end } = clipped(item.start, item.end, bounds, calendar);
    const top = scale.toY(start);
    const height = Math.max(minHeight(item), end === null ? 0 : scale.toY(end) - top);
    const cells: Cell<T>[] = [{ item, lane: 0, top, bottom: top + height }];
    for (const child of children.get(item.key) ?? []) {
      if (seen.has(child.key)) continue;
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
  for (const item of timed) if (!seen.has(item.key)) put(item);
  const placed = groups.flat().map(({ item, lane, top, bottom }) => ({ item, lane, y: top, height: bottom - top }));
  return { placed, lanes: Math.max(1, ...placed.map((one) => one.lane + 1)) };
}

/** プロットの札・長期の行の左右の丸点。右(out)から引いた線を落とした先を子に、左(in)からなら親にする。top を省くと上下の真ん中(CSS) */
function Ports({ top }: { top?: number }) {
  const style = top === undefined ? undefined : { top };
  return (
    <>
      <span className="overview-port in" data-port="in" style={style} />
      <span className="overview-port out" data-port="out" style={style} />
    </>
  );
}

const laneLeft = (lane: number) => lane * TREE_LANE_WIDTH + TREE_LANE_PAD;
const laneRight = (lane: number) => (lane + 1) * TREE_LANE_WIDTH - TREE_LANE_PAD;

/**
 * 親の札の右から子の札の左へ、筋の間の余白で折れる線(出来事のタイムラインと同じ)。
 * 子が隣より右の筋にあれば、横の線は間の筋が空いた高さに通す。その高さが親の期間の外なら、親のすぐ右の余白で縦に折ってから渡る
 */
function treeLinks<T extends Card>(
  placed: PlacedCard<T>[],
  parentOf: (item: T) => string | null,
  otherParentsOf: (item: T) => string[],
) {
  const byId = new Map(placed.map((one) => [one.item.key, one]));
  // 筋ごとの札の上端・下端。親子の線が、間の筋の札を横切らない高さを探すのに使う
  const byLane = new Map<number, PlacedCard<T>[]>();
  for (const one of placed) byLane.set(one.lane, [...(byLane.get(one.lane) ?? []), one]);
  const clear = (from: number, to: number, y: number) => {
    for (let lane = from; lane < to; lane++)
      if ((byLane.get(lane) ?? []).some((one) => one.y + TREE_MARGIN <= y && y <= one.y + one.height - TREE_MARGIN))
        return false;
    return true;
  };
  /** 札を置いた親(一つ目の親)への線。子は親のすぐ右の筋より右にある */
  const placedLink = (parent: PlacedCard<T>, child: PlacedCard<T>) => {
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
    return { key: `${parent.item.key}-${child.item.key}`, parent: parent.item.key, child: child.item.key, d, other: false };
  };
  /** ほかの親への線(点線)。親が子より右・同じ筋にあれば、親の左から子の左の余白へ回り込む */
  const otherLink = (parent: PlacedCard<T>, child: PlacedCard<T>) => {
    if (parent.lane < child.lane) return { ...placedLink(parent, child), other: true };
    const [y1, y2] = [parent.y + ITEM_HEIGHT / 2, child.y + ITEM_HEIGHT / 2];
    const [x1, x2] = [laneLeft(parent.lane), laneLeft(child.lane)];
    const xm = x2 - TREE_LANE_PAD;
    const d = `M ${x1} ${y1} H ${xm} V ${y2} H ${x2}`;
    return { key: `${parent.item.key}-${child.item.key}`, parent: parent.item.key, child: child.item.key, d, other: true };
  };
  return placed.flatMap((child) => {
    const parentId = parentOf(child.item);
    const parent = parentId == null ? undefined : byId.get(parentId);
    const others = otherParentsOf(child.item).flatMap((id) => byId.get(id) ?? []);
    return [...(parent ? [placedLink(parent, child)] : []), ...others.map((other) => otherLink(other, child))];
  });
}

export default function OverviewPage() {
  const search = useSearchParams();
  const storyId = Number(search.get("story_id")) || null;
  // 時刻は選んだ章の暦で数える。API も同じ暦で時刻を出す
  const scope = useStoryScope(storyId);
  const calendar = scope?.calendar ?? null;

  const [data, setData] = useState<OverviewResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<View>(DEFAULT_VIEW);
  const [filter, setFilter] = useState<Filter>(DEFAULT_FILTER);
  useEffect(() => {
    setView(savedView(VIEW_STORAGE_KEY));
    setFilter(savedFilter());
  }, []);
  // viewport は見える高さ
  const { box, scrollRef, scrollBoxRef } = useScrollBox();
  const [screen, setScreen] = useState(0);
  const [scrollTop, setScrollTop] = useState(0);
  // 押した出来事のモーダル(読むだけ)
  const [selected, setSelected] = useState<OverviewEvent | null>(null);
  // 押した・足すプロットの右の枠
  const [plotEdit, setPlotEdit] = useState<OverviewPlotEdit | null>(null);
  const [savingPlot, setSavingPlot] = useState(false);
  const [plotError, setPlotError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [drag, setDrag] = useState<Drag | null>(null);
  const [pending, setPending] = useState<Pending>(NO_PENDING);
  const [applying, setApplying] = useState(false);
  const pendingCount = pending.size;
  const [link, setLink] = useState<PickedLink | null>(null);
  // 乗せている長期の列のプロット。札の列にある親子の札を縁取る(長期の列とは線を引かないので)
  const [hoverLong, setHoverLong] = useState<number | null>(null);
  const openPage = useOpenPage();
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
    remember(FILTER_STORAGE_KEY, { ...next, groupId: null });
  };
  const navigate = useReplaceQuery("/overview");
  // 群れの絞り込みは章を変えたら外す
  useEffect(() => setFilter((f) => (f.groupId === null ? f : { ...f, groupId: null })), [storyId]);
  const groupOptions = useOptions(filter.groupId === null ? null : "social_group");
  const groupLabel = (id: number) => T.nameId(groupOptions.find((o) => o.id === id)?.label ?? null, id);
  useRecentChapter(
    storyId,
    useCallback((id: number) => navigate({ story_id: id }), [navigate]),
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

  // 作品の名前。話の吹き出しに出す
  const storyNames = useMemo(() => {
    const map = new Map<number, string>();
    if (data) map.set(data.story_id, data.story_name ?? T.nameId(null, data.story_id));
    for (const episode of data?.episodes ?? [])
      if (!map.has(episode.story_id)) map.set(episode.story_id, episode.story_name ?? T.nameId(null, episode.story_id));
    return map;
  }, [data]);
  const storyLabel = (id: number) => storyNames.get(id) ?? T.nameId(null, id);

  // 溜めた変更を当てた話とプロット。札の置き場所も、親子・子孫のたどり方も、この値で決める。話の時刻はそのプロットの時刻
  const shown = useMemo(() => {
    if (!data) return null;
    const ranges = new Map(data.plots.map((plot) => [plot.id, pending.get(plot.id)?.range]));
    return {
      episodes: data.episodes.map((episode) => ({ ...episode, ...ranges.get(episode.plot_id) })),
      plots: data.plots.map((plot) => {
        const change = pending.get(plot.id);
        return { ...plot, ...change?.range, ...(change?.parents !== undefined ? { parent_plot_ids: change.parents } : {}) };
      }),
    };
  }, [data, pending]);
  const episodes = useMemo(() => shown?.episodes ?? [], [shown]);
  // 溜めた変更を当てたプロットを id で引く表と、プロットごとの子(読んである分)
  const plotById = useMemo(() => new Map((shown?.plots ?? []).map((plot) => [plot.id, plot])), [shown]);
  const childIds = useMemo(() => {
    const map = new Map<number, number[]>();
    for (const plot of shown?.plots ?? [])
      for (const parent of plot.parent_plot_ids) map.set(parent, [...(map.get(parent) ?? []), plot.id]);
    return map;
  }, [shown]);
  // 絞り込んだプロットと出来事
  const plots = useMemo(
    () =>
      (shown?.plots ?? []).filter(
        (plot) =>
          (filter.origin === "all" || (filter.origin === "ai" ? plot.origin === "ai" : plot.origin !== "ai")) &&
          (filter.groupId === null || plot.social_group_ids.includes(filter.groupId)),
      ),
    [shown, filter],
  );
  // プロットの枠の前後のボタンで移る順。札と同じく溜めた変更を当てた時刻の順で、時刻の無いものは後ろに id 順
  const plotSteps = useMemo(() => {
    const at = (plot: OverviewPlot) => dayOf(plot.start, calendar) ?? Infinity;
    return [...plots].sort((a, b) => at(a) - at(b) || a.id - b.id);
  }, [plots, calendar]);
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
  // 札の列に並べる札。出来事は結んだ話(`episode_event` の早い方)のプロットの子、話に結んでいなければ親の出来事の子。
  // 親が期間の外・絞り込みの外なら根に置く
  const nodes: Node[] = useMemo(
    () => [
      ...plots.map((plot) => ({ kind: "plot" as const, key: plotKey(plot.id), start: plot.start, end: plot.end, item: plot })),
      ...events.map((event) => ({ kind: "event" as const, key: eventKey(event.id), start: event.start, end: event.end, item: event })),
    ],
    [plots, events],
  );
  // プロットの札は、並んでいる親のうち一つ目の下に置き、ほかの親とは線だけで結ぶ
  const shownPlotIds = useMemo(() => new Set(plots.map((plot) => plot.id)), [plots]);
  const placedParentOf = useCallback(
    (plot: OverviewPlot) => plot.parent_plot_ids.find((id) => shownPlotIds.has(id)) ?? null,
    [shownPlotIds],
  );
  const otherParentKeys = useCallback(
    (node: Node): string[] => {
      if (node.kind !== "plot") return [];
      const placedParent = placedParentOf(node.item);
      return node.item.parent_plot_ids.filter((id) => id !== placedParent && shownPlotIds.has(id)).map(plotKey);
    },
    [placedParentOf, shownPlotIds],
  );
  const parentKeys = useMemo(() => {
    const plotOf = new Map<number, number>();
    for (const episode of episodes)
      for (const eventId of episode.event_ids) if (!plotOf.has(eventId)) plotOf.set(eventId, episode.plot_id);
    return (node: Node): string | null => {
      if (node.kind === "plot") {
        const parent = placedParentOf(node.item);
        return parent === null ? null : plotKey(parent);
      }
      const plotId = plotOf.get(node.item.id);
      if (plotId !== undefined) return plotKey(plotId);
      return node.item.parent_event_id == null ? null : eventKey(node.item.parent_event_id);
    };
  }, [episodes, placedParentOf]);

  // 軸は章の話・プロットの期間(API が読む期間)だけにする。章の外の話・プロット・出来事は、その期間に掛かるものだけを期間の中に切り詰めて置き、
  // 軸を広げない(広げると、章と関わりの無い時期まで延びてスクロールしきれない)
  const bounds: Bounds | null = useMemo(() => {
    if (!scope || !data) return null;
    const since = dayOf(data.since, scope.calendar);
    const until = dayOf(data.until, scope.calendar);
    if (since === null || until === null) return null;
    let [from, to] = [since, until];
    for (const item of [...episodes, ...plots]) {
      const start = dayOf(item.start, scope.calendar);
      if (!item.in_story || start === null) continue;
      from = Math.min(from, start);
      to = Math.max(to, dayOf(item.end, scope.calendar) ?? start);
    }
    return { from, to };
  }, [data, episodes, plots, scope]);
  const spans: Span[] = useMemo(() => {
    if (!scope || !bounds) return [];
    const all: Span[] = [timeSpan(bounds.from, bounds.to)];
    for (const item of nodes) {
      if (dayOf(item.start, scope.calendar) === null) continue;
      const { start, end } = clipped(item.start, item.end, bounds, scope.calendar);
      all.push(timeSpan(start, end));
    }
    return all;
  }, [bounds, nodes, scope]);
  const scale = useMemo(
    () => scaleOf(spans, null, view, box.viewport, calendar),
    [spans, view, box.viewport, calendar],
  );
  // 画面より長い札(始まりが画面の上、終わりが画面の下の外)。札にすると画面を埋めるので、長期の列に一覧で出す。
  // スクロールのたびに札を置き直さないよう、どれが長いかが変わったときだけ組み直す。
  // 札を列から出し入れすると列の幅が変わり、見える高さ(横のスクロールバー)と縮尺が揺れて、境目の札が二つの列を行き来し続ける。
  // それを止めるため、長期の列にある札は LONG_SLACK px 内側に入るまでそのままにする
  const [longKey, setLongKey] = useState("");
  const nextLongKey = (() => {
    if (!scale || box.viewport === 0) return "";
    const before = new Set(longKey.split(","));
    const [from, to] = [scale.fromY(scrollTop), scale.fromY(scrollTop + box.viewport)];
    const [keepFrom, keepTo] = [scale.fromY(scrollTop + LONG_SLACK), scale.fromY(scrollTop + box.viewport - LONG_SLACK)];
    return nodes
      .filter((node) => {
        const start = dayOf(node.start, calendar);
        const end = dayOf(node.end, calendar);
        if (start === null || end === null) return false;
        return before.has(node.key) ? start < keepFrom && end > keepTo : start < from && end > to;
      })
      .map((node) => node.key)
      .join(",");
  })();
  if (nextLongKey !== longKey) setLongKey(nextLongKey);
  const longNodes = useMemo(() => {
    const keys = new Set(longKey.split(",").filter(Boolean));
    return nodes
      .filter((node) => keys.has(node.key))
      .sort(
        (a, b) =>
          Number(b.kind === "plot") - Number(a.kind === "plot") ||
          (dayOf(a.start, calendar) ?? 0) - (dayOf(b.start, calendar) ?? 0) ||
          a.key.localeCompare(b.key),
      );
  }, [nodes, longKey, calendar]);
  const tree: Tree<Node> = useMemo(() => {
    if (!scale || !bounds) return { placed: [], lanes: 1 };
    const rank = (node: Node) => (node.kind === "event" ? node.item.importance : ROOT_RANK);
    const long = new Set(longNodes.map((node) => node.key));
    return packTree(
      nodes.filter((node) => !long.has(node.key)),
      parentKeys,
      rank,
      nodeMinHeight,
      scale,
      bounds,
      calendar,
    );
  }, [nodes, longNodes, parentKeys, scale, bounds, calendar]);
  const ticks = useMemo(
    () => (scale ? axisTicksOf(scale, spans, view.squeeze, screen, box.viewport, calendar) : []),
    [scale, spans, view.squeeze, screen, box.viewport, calendar],
  );
  // 読み込んだら、章の最初の話(無ければ最初のプロット)が画面の上の方に来るようにスクロールする
  useLayoutEffect(() => {
    const element = scrollRef.current;
    const first = data?.episodes.find((episode) => episode.in_story) ?? data?.plots.find((plot) => plot.in_story);
    if (!element || !scale || !first || storyId === null || scrolledFor.current === storyId) return;
    scrolledFor.current = storyId;
    element.scrollTop = Math.max(0, scale.toY(dayOf(first.start, calendar) ?? 0) - box.viewport / 4);
  }, [data, scale, storyId, box.viewport, calendar, scrollRef]);

  // 画面の高さが変わって縮尺の px が変わったら(知らせの行が出入りしたときなど)、前の縮尺で上端にあった時刻を上端に置き直す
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
  }, [scale, scrollRef]);

  const onScroll = () => {
    const element = scrollRef.current;
    if (!element || box.viewport === 0) return;
    setScreen(Math.floor(element.scrollTop / box.viewport));
    setScrollTop(element.scrollTop);
  };

  const plotDirty = !!plotEdit && plotFormDirty(plotEdit);
  const canSavePlot = plotDirty && !savingPlot && !!plotEdit?.form.name.trim();

  useWarnBeforeUnload(plotDirty || pendingCount > 0);

  /** 溜めた変更を捨てる。捨ててよいかを尋ね、捨てないなら false */
  const discardPending = () => {
    if (pendingCount > 0 && !window.confirm(T.timeline.confirmDiscard(pendingCount))) return false;
    setPending(NO_PENDING);
    return true;
  };

  /** プロットの枠を閉じる。書きかけがあれば捨ててよいかを尋ね、捨てないなら false */
  const closePlot = () => {
    if (plotDirty && !window.confirm(T.overview.confirmDiscardPlot)) return false;
    setPlotEdit(null);
    setPlotError(null);
    return true;
  };

  /** 押したプロット(話の付いたプロットも)を、名前・時刻・本文を直す右の枠に開く。時刻は溜めた変更を当てた値 */
  const openPlot = (plot: OverviewPlot, e: OpenModifiers) => {
    if (inNewTab(e)) return openInNewTab(`/tables/plot/${plot.id}`);
    if (plotEdit?.id === plot.id || !closePlot()) return;
    const shownPlot = plotById.get(plot.id) ?? plot;
    const form = { name: plot.name, text: plot.text, start: shownPlot.start, end: shownPlot.end };
    setPlotEdit({ id: plot.id, episodeId: plot.episode_id, saved: form, form });
  };

  /** プロットの列の空いた所を押したら、その時刻に話の付かないプロットを足す枠を出す */
  const onPlotTrackClick = (e: MouseEvent<HTMLDivElement>) => {
    // 線のボタンを出しているときは、空いた所を押したらボタンを閉じるだけにする
    if (link) return setLink(null);
    addPlotAt(e.clientY, e.currentTarget);
  };

  /** 札の列(track)の画面の高さ clientY の時刻に、話の付かないプロットを足す枠を出す。newLink があれば、保存するときにその親子も結ぶ */
  const addPlotAt = (clientY: number, track: HTMLElement, newLink?: NewLink) => {
    if (!scale || storyId === null || !closePlot()) return;
    hide();
    setMessage(null);
    const day = snapDay(scale.fromY(clientY - track.getBoundingClientRect().top), scale.pxPerDay, calendar);
    const form = { name: "", text: "", start: formatStamp(fromDayNumber(day, calendar)), end: null };
    setPlotEdit({ id: null, episodeId: null, saved: form, form, link: newLink });
  };

  /** 別のページへ移る(Ctrl(⌘)を押しながらなら別タブで開き、書きかけは残る) */
  const leaveTo = (url: string, e?: OpenModifiers) => {
    if (!inNewTab(e)) {
      if (plotDirty && !window.confirm(T.overview.confirmDiscardPlot)) return;
      if (pendingCount > 0 && !window.confirm(T.timeline.confirmDiscard(pendingCount))) return;
    }
    openPage(url, e);
  };

  /** 右の枠からの書き込み。書いているあいだ枠を止め、しくじったら枠に出す */
  const withPlotSaving = async (write: () => Promise<void>) => {
    setSavingPlot(true);
    setPlotError(null);
    setMessage(null);
    try {
      await write();
    } catch (e) {
      setPlotError(e instanceof Error ? e.message : String(e));
    } finally {
      setSavingPlot(false);
    }
  };

  /** プロットの枠の名前・時刻・本文を書く。足すプロットは選んだ章の作品に足す。
   * 時刻を書いたら、そのプロットに溜めてあった時刻の変更は外す(親の変更は残す) */
  const savePlot = async () => {
    if (!plotEdit || !canSavePlot || storyId === null) return;
    const { id, form, saved, link: newLink } = plotEdit;
    const { start } = form;
    const moved = form.start !== saved.start || form.end !== saved.end;
    await withPlotSaving(async () => {
      const write =
        id === null
          ? toStoryCalendar(
              {
                story_id: storyId,
                name: form.name,
                text: form.text,
                start,
                end: form.end,
                ...(newLink?.as === "child" ? { parent_plot_ids: [newLink.plot] } : {}),
              },
              storyId,
              calendar,
            )
              .then(commitPlot)
              .then((created) => (newLink?.as === "parent" ? addParent(newLink.plot, Number((created.result as Rec).id)) : null))
          : convertForWrite(
              {
                id,
                ...(form.name !== saved.name ? { name: form.name } : {}),
                ...(form.text !== saved.text ? { text: form.text } : {}),
                ...(moved ? { start: form.start, end: form.end } : {}),
              },
              ["start", "end"],
              calendar,
              { table: "plot", id },
            ).then(commitPlot);
      const fresh = await trackSaving(write.then(reread));
      invalidateOptions("plot");
      // 話の題はプロットの名前
      if (plotEdit.episodeId !== null) invalidateOptions("episode");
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
        if (moved)
          setPending((p) => {
            const change = p.get(id);
            if (!change?.range) return p;
            const plots = new Map(p);
            if (change.parents === undefined) plots.delete(id);
            else plots.set(id, { parents: change.parents });
            return plots;
          });
        setMessage(T.timeline.saved(label));
      }
    });
  };

  /**
   * 足したプロット parent を、プロット child の親に足して書く。db の親に足して書き、child に溜めた親の変更があれば、そこにも足す
   * (溜めた分を保存したときに外れないように)
   */
  const addParent = async (child: number, parent: number) => {
    const saved = data?.plots.find((one) => one.id === child)?.parent_plot_ids ?? [];
    await commitPlot({ id: child, parent_plot_ids: [...saved, parent] });
    setPending((p) => {
      const change = p.get(child);
      if (change?.parents === undefined) return p;
      return new Map(p).set(child, { ...change, parents: [...change.parents, parent] });
    });
  };

  /** 話の付かないプロットから話を作る。題・時刻はプロットのもの(作った話は本文を書くまで緑の札のまま) */
  const createEpisodeOf = async (plotId: number) => {
    await withPlotSaving(async () => {
      const [created, fresh] = await trackSaving(
        createRecord("episode", { plot_id: plotId }).then(async (created) => [created, await reread()] as const),
      );
      invalidateOptions("episode");
      setData(fresh);
      setPlotEdit(null);
      setMessage(T.overview.createdEpisode(T.nameId(created.label, Number(created.record.id))));
    });
  };

  /** 話の付かないプロットを消す。子のプロットが残っていれば入口が止める */
  const removePlot = async (id: number) => {
    const label = T.nameId(plotEdit?.saved.name, id);
    if (!window.confirm(T.overview.confirmDeletePlot(label))) return;
    await withPlotSaving(async () => {
      const fresh = await trackSaving(deletePlot(id).then(reread));
      invalidateOptions("plot");
      setData(fresh);
      // 消したプロットに溜めてあった変更と、消したプロットを親にする溜めた結び直しは当てられないので外す
      setPending((p) => {
        const plots = new Map<number, PlotChange>();
        for (const [one, change] of p) {
          if (one === id) continue;
          plots.set(one, change.parents?.includes(id) ? { ...change, parents: change.parents.filter((parent) => parent !== id) } : change);
        }
        return plots;
      });
      setPlotEdit(null);
      setMessage(T.overview.deletedPlot(label));
    });
  };

  /** プロットの時刻・親の変更を溜める(前に溜めた分に重ねる) */
  const stagePlot = (id: number, change: PlotChange) =>
    setPending((p) => {
      const original = data?.plots.find((one) => one.id === id);
      const next = { ...p.get(id), ...change };
      if (original && next.range && sameRange(original, next.range)) delete next.range;
      if (original && next.parents !== undefined && sameIds(next.parents, original.parent_plot_ids)) delete next.parents;
      const plots = new Map(p);
      if (next.range === undefined && next.parents === undefined) plots.delete(id);
      else plots.set(id, next);
      return plots;
    });

  /** 溜めた変更を一つのトランザクションでまとめて書き、読んである期間を読み直す。時刻はプロットごとにその行の暦の桁に直す */
  const applyPending = async () => {
    if (pendingCount === 0 || applying) return;
    const sent = pending;
    setApplying(true);
    setError(null);
    setMessage(null);
    try {
      const fresh = await trackSaving(
        Promise.all(
          [...sent].map(([id, change]) =>
            convertForWrite(
              {
                id,
                ...(change.range ? { start: change.range.start, end: change.range.end } : {}),
                ...(change.parents !== undefined ? { parent_plot_ids: change.parents } : {}),
              },
              ["start", "end"],
              calendar,
              { table: "plot", id },
            ),
          ),
        )
          .then(commitPlots)
          .then(reread),
      );
      // 読み直した値と溜めた分を外すのを同じ描画で替え、札が元の所へ一度戻って見えないようにする
      setData(fresh);
      setPending(NO_PENDING);
      setMessage(T.overview.applied(sent.size));
    } catch (e) {
      setError(T.timeline.applyFailed(e instanceof Error ? e.message : String(e)));
    } finally {
      setApplying(false);
    }
  };

  /** 今の(溜めた変更を当てた)親のプロット */
  const parentsOf = (id: number) => plotById.get(id)?.parent_plot_ids ?? [];

  /** 丸点から引いた線を落とした先と結ぶ。右の点(out)からなら落とした先を子に、左の点(in)からなら落とした先を親にする。
   * 今の親はそのまま残し、親を一つ足す */
  const stageWire = (plot: OverviewPlot, mode: DragMode, over: number) => {
    const [child, parent] = mode === "out" ? [over, plot.id] : [plot.id, over];
    const parents = parentsOf(child);
    if (!parents.includes(parent)) stagePlot(child, { parents: [...parents, parent] });
  };

  // プロットの枠を開いていればそれを、溜めた変更があればそれを保存する
  useSaveShortcut(() => {
    if (plotEdit) {
      if (canSavePlot) void savePlot();
    } else if (!selected && pendingCount > 0) void applyPending();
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
    if (!d || d.long || isWire(d.mode) || d.over !== null || Math.abs(d.dy) <= DRAG_THRESHOLD) return null;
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

  /** id から next(子か親)をたどって届くプロット(読んである分。id は入れない) */
  const reach = (id: number, next: (at: number) => number[]) => {
    const found = new Set<number>();
    const walk = (at: number) => {
      for (const one of next(at))
        if (!found.has(one)) {
          found.add(one);
          walk(one);
        }
    };
    walk(id);
    return found;
  };
  const descendantsOf = (id: number) => reach(id, (at) => childIds.get(at) ?? []);
  const ancestorsOf = (id: number) => reach(id, parentsOf);

  /** 指の下のプロットの札か、長期の列のプロットの行。blocked(結ぶと親子が輪になるプロット)は除く */
  const plotUnder = (x: number, y: number, blocked: Set<number>) =>
    cardUnder(x, y, ".overview-tree .overview-plot[data-id], .overview-long-row.plot[data-id]", blocked);

  /** 指の下が札の列の空いた所(札・長期の列の上でない)なら、札の列 */
  const emptyTrackUnder = (x: number, y: number) => {
    const under = document.elementsFromPoint(x, y);
    const track = under.find((el) => el.matches(".overview-tree"));
    return track instanceof HTMLElement && !under.some((el) => el.closest(".timeline-item, .overview-long-list")) ? track : null;
  };

  /**
   * プロットの札を掴む。上端・下端の帯(data-edge)を掴んだら期間を、左右の丸点(data-port)を掴んだら親子の線を、
   * それ以外は札ごと時刻を動かす。長期の列の行(long)も左右の丸点から線を引け、行そのものは重ねた先の子にするためだけに掴む(時刻は動かさない)。
   * 子にするプロットに、その子孫は親として結べない
   */
  const onItemDown = (e: PointerEvent<HTMLElement>, id: number, long = false) => {
    if (e.button !== 0 || applying) return;
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    hide();
    setLink(null);
    const { edge, port } = (e.target as HTMLElement).dataset;
    const mode: DragMode =
      port === "out" || port === "in" ? port : !long && (edge === "start" || edge === "end") ? edge : "move";
    const blocked =
      mode === "move" || mode === "in"
        ? new Set([id, ...descendantsOf(id)])
        : mode === "out"
          ? new Set([id, ...ancestorsOf(id)])
          : new Set<number>();
    const from = isWire(mode) ? centerOf(e.target as HTMLElement) : null;
    setDrag({
      id,
      mode,
      long,
      startX: e.clientX,
      startY: e.clientY,
      dx: 0,
      dy: 0,
      over: null,
      blocked,
      from: from ?? { x: e.clientX, y: e.clientY },
      to: null,
    });
  };

  const onItemMove = (e: PointerEvent<HTMLElement>) => {
    if (!drag) return;
    const moved = Math.abs(e.clientX - drag.startX) > DRAG_THRESHOLD || Math.abs(e.clientY - drag.startY) > DRAG_THRESHOLD;
    const under = (drag.mode === "move" || isWire(drag.mode)) && moved ? plotUnder(e.clientX, e.clientY, drag.blocked) : null;
    setDrag({
      ...drag,
      dx: e.clientX - drag.startX,
      dy: e.clientY - drag.startY,
      over: under ? Number(under.dataset.id) : null,
      to: isWire(drag.mode) && under ? centerOf(under.querySelector(`.overview-port.${drag.mode === "out" ? "in" : "out"}`)) : null,
    });
  };

  /**
   * プロットの札を離す。動かさずに離したら開き、プロットの札に重ねたらその子にし(時刻は動かさない)、それ以外は動かした時刻にする。
   * 丸点から引いた線は、プロットの札の上で離したときだけ結ぶ。話の付いたプロットを動かすと、話の時刻も変わる。
   * 重ねる先・線を落とす先には、長期の列のプロットの行も使える(札の列に無い長いプロットとも結べる)。
   * どれも溜めるだけで、書くのは保存のボタンを押したとき
   */
  const onItemUp = (e: PointerEvent<HTMLElement>) => {
    if (!drag) return;
    const d = { ...drag, dx: e.clientX - drag.startX, dy: e.clientY - drag.startY };
    setDrag(null);
    const plot = plotById.get(d.id);
    if (!plot) return;
    if (isWire(d.mode)) {
      if (d.over !== null) return stageWire(plot, d.mode, d.over);
      // 札の列の空いた所で離したら、そこにプロットを足す枠を出す(保存すると、線を引いた向きに親子を結ぶ)
      const track = emptyTrackUnder(e.clientX, e.clientY);
      if (track) addPlotAt(e.clientY, track, { plot: plot.id, as: d.mode === "out" ? "child" : "parent" });
      return;
    }
    // Ctrl(⌘)を押しながらなら、行のページを別タブで開く
    if (Math.abs(d.dx) <= DRAG_THRESHOLD && Math.abs(d.dy) <= DRAG_THRESHOLD) return openPlot(plot, e);
    // 重ねた札を一つ目の親にして、その下に置く。ほかの親はそのまま残す
    if (d.over !== null) return stagePlot(plot.id, { parents: [d.over, ...plot.parent_plot_ids.filter((id) => id !== d.over)] });
    if (d.long) return;
    const range = draggedRange({ start: plot.start, end: plot.end }, d);
    if (range && !sameRange(range, plot)) stagePlot(plot.id, { range });
  };

  /** 札を掴んでいるあいだ、札を動かしたあとの時刻の所に描く。返すのは上端・高さと、動かしたあとの時刻 */
  const dragPreview = (id: number, range: TimeRange, minHeight: number) => {
    if (!scale || drag?.id !== id) return null;
    const moved = draggedRange(range, drag);
    if (!moved) return null;
    const y = scale.toY(dayOf(moved.start, calendar) ?? 0);
    const end = dayOf(moved.end, calendar);
    return { y, height: Math.max(minHeight, end === null ? 0 : scale.toY(end) - y), range: moved };
  };

  // 丸点から線を引いているあいだの掴み
  const wiring = drag && isWire(drag.mode) ? drag : null;
  const plotName = (id: number) => plotById.get(id)?.name || `#${id}`;
  /** 掴んでいる札・行を別のプロットに重ねているとき、離すとどう結ぶか */
  const dropHint = (id: number) =>
    drag?.id === id &&
    drag.over !== null && (
      <span className="timeline-target">
        {" "}
        → {(drag.mode === "out" ? T.overview.parentOf : T.overview.childOf)(plotName(drag.over))}
      </span>
    );

  /** プロットの札・長期の行を掴んで動かす口。long は長期の行 */
  const grabPlot = (id: number, long = false) => ({
    onPointerDown: (e: PointerEvent<HTMLElement>) => onItemDown(e, id, long),
    onPointerMove: onItemMove,
    onPointerUp: onItemUp,
    onPointerCancel: () => setDrag(null),
  });

  /** 押した出来事を読むだけの枠に開く(Ctrl(⌘)を押しながらなら、行のページを別タブで開く) */
  const openEvent = (event: OverviewEvent, e: OpenModifiers) => {
    hide();
    if (inNewTab(e)) openInNewTab(`/tables/event/${event.id}`);
    else setSelected(event);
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
  const eventTip = (event: OverviewEvent) => (parentIds.has(event.id) ? [T.overview.arc, ...eventLines(event)] : eventLines(event));
  const plotTip = (plot: OverviewPlot) => [T.nameId(plot.name, plot.id), ...plotLines(plot)];
  const plotLines = (plot: OverviewPlot) => [
    T.span(plot.start, plot.end) || plot.start,
    storyLabel(plot.story_id),
    plot.location_name ?? "",
    plot.character_ids.map((id) => names.get(id)).join(", "),
  ];
  /** 札の置き場所(筋と上端・高さ)。上下を TREE_MARGIN ずつ空ける */
  const cardStyle = (lane: number, y: number, height: number): CSSProperties => ({
    left: laneLeft(lane),
    top: y + TREE_MARGIN,
    width: TREE_LANE_WIDTH - 2 * TREE_LANE_PAD,
    height: height - 2 * TREE_MARGIN,
  });

  /**
   * 札の列。プロット(緑。話の付いたプロットは、本文があれば黄、投稿していれば青)の右に子のプロット、話の右に結んだ出来事(灰)を置き、親子の線を引く。
   * プロットは札ごと・上端・下端を動かして時刻を変え(話の付いたプロットなら話の時刻も)、左右の丸点から線を引いて親子を結び、
   * プロットどうしの線を押して外す。話の付かないプロットを押すと名前と本文を直すモーダル、話の付いたプロットを押すと右の枠に話を、
   * 出来事を押すと読むだけのモーダルを開く。空いた所を押すとプロットを足す
   */
  const renderTree = () => {
    const { placed, lanes } = tree;
    const linkedIds = new Set(hoverLong === null ? [] : [...parentsOf(hoverLong), ...(childIds.get(hoverLong) ?? [])]);
    const links = treeLinks(placed, parentKeys, otherParentKeys);
    // 札の丸点は、札の上から ITEM_HEIGHT / 2 の高さ(親子の線が付く高さ)に置く
    const ports = <Ports top={ITEM_HEIGHT / 2 - TREE_MARGIN - 1} />;
    const isPlotKey = (key: string) => key.startsWith("pl");
    const plotIdOf = (key: string) => Number(key.slice(2));
    const target = (range: TimeRange) => (
      <span className="timeline-target"> → {T.span(range.start, range.end) || range.start}</span>
    );

    const renderPlot = (plot: OverviewPlot, y: number, height: number, lane: number) => {
      const preview = dragPreview(plot.id, plot, minHeightOf(plot));
      const dragging = drag?.id === plot.id;
      return (
        <div
          key={plotKey(plot.id)}
          data-id={plot.id}
          className={[
            "timeline-item",
            "overview-plot",
            plot.episode_posted ? "posted" : plot.episode_written ? "unposted" : "",
            plot.end ? "" : "point",
            plot.in_story ? "" : "overview-other-plot",
            plotEdit?.id === plot.id ? "selected" : "",
            linkedIds.has(plot.id) ? "linked" : "",
            dragging ? "dragging" : "",
            drag?.over === plot.id ? "drop-target" : "",
            pending.has(plot.id) ? "changed" : "",
            applying && pending.has(plot.id) ? "saving" : "",
          ].join(" ")}
          style={cardStyle(lane, preview?.y ?? y, preview?.height ?? height)}
          {...grabPlot(plot.id)}
          // 下の列へ届くと、プロットを足すモーダルが出てしまう
          onClick={(e) => e.stopPropagation()}
          onMouseMove={(e) => !drag && show(e, plotTip(plot))}
          onMouseLeave={hide}
        >
          {edges}
          {ports}
          <span className="timeline-text">
            <span className="overview-id">pl{plot.id}</span>
            {plot.name}
            {preview && target(preview.range)}
            {dropHint(plot.id)}
          </span>
        </div>
      );
    };

    const renderEvent = (event: OverviewEvent, y: number, height: number, lane: number) => (
      <div
        key={eventKey(event.id)}
        className={[
          "timeline-item",
          "overview-event",
          event.end ? "" : "point",
          selected?.id === event.id ? "selected" : "",
        ].join(" ")}
        style={cardStyle(lane, y, height)}
        onClick={(e) => {
          e.stopPropagation();
          openEvent(event, e);
        }}
        onMouseMove={(e) => show(e, eventTip(event))}
        onMouseLeave={hide}
      >
        <span className="timeline-text">
          <span className="overview-id">ev{event.id}</span>
          {event.name}
        </span>
      </div>
    );

    return (
      <div
        className="timeline-track overview-tree"
        style={{ width: lanes * TREE_LANE_WIDTH, height: scale?.height }}
        onClick={onPlotTrackClick}
      >
        {/* プロットどうしの線を押すと、親子を外すボタンを出す。細い線でも押せるよう、透明の太い線を重ねる。話・出来事への線は引くだけ */}
        <svg className="overview-links" width={lanes * TREE_LANE_WIDTH} height={scale?.height ?? 0}>
          {links.map((one) =>
            isPlotKey(one.parent) && isPlotKey(one.child) ? (
              <g
                key={one.key}
                className={[one.other ? "other" : "", link?.parent === plotIdOf(one.parent) && link.child === plotIdOf(one.child) ? "picked" : ""].join(" ")}
                onClick={(e) => {
                  e.stopPropagation();
                  hide();
                  const box = e.currentTarget.ownerSVGElement?.getBoundingClientRect();
                  if (box)
                    setLink({
                      parent: plotIdOf(one.parent),
                      child: plotIdOf(one.child),
                      x: e.clientX - box.left,
                      y: e.clientY - box.top,
                    });
                }}
              >
                <path className="overview-link-hit" d={one.d} />
                <path className="overview-link" d={one.d} />
              </g>
            ) : (
              <path key={one.key} className="overview-link fixed" d={one.d} />
            ),
          )}
        </svg>
        {link && (
          <div className="overview-link-menu" style={{ left: link.x, top: link.y }} onClick={(e) => e.stopPropagation()}>
            <span className="hint">{T.overview.linkOf(plotName(link.parent), plotName(link.child))}</span>
            <button
              type="button"
              className="danger"
              onClick={() => {
                setLink(null);
                stagePlot(link.child, { parents: parentsOf(link.child).filter((id) => id !== link.parent) });
              }}
            >
              {T.overview.unlink}
            </button>
            <button type="button" className="ghost" title={T.close} onClick={() => setLink(null)}>
              ×
            </button>
          </div>
        )}
        {placed.map(({ item: node, y, height, lane }) =>
          node.kind === "plot" ? renderPlot(node.item, y, height, lane) : renderEvent(node.item, y, height, lane),
        )}
      </div>
    );
  };

  /**
   * 長期の列。始まりも終わりも画面の外にあるプロット(上に)と出来事を、時刻の順に一覧にする。
   * 時刻は日付だけを出す(時・分まで出すとスマホの細い列で行が何行にも折れる)。
   * 押すと札と同じモーダルを開く。画面の高さに貼り付き、札とは別にスクロールする。
   * プロットの行は札と同じく掴んで別のプロットに重ねるとその子にでき、札や行を重ねる先・線を落とす先にもなる
   */
  const renderLongList = () => (
    <div className="overview-long-list" style={{ height: box.viewport }}>
      <ol>
        {longNodes.map((node) => {
          const plot = node.kind === "plot" ? node.item : null;
          const event = node.kind === "event" ? node.item : null;
          const id = node.item.id;
          return (
            <li
              key={node.key}
              data-id={plot ? id : undefined}
              className={[
                "overview-long-row",
                plot ? "plot" : "event",
                plot?.episode_posted ? "posted" : plot?.episode_written ? "unposted" : "",
                plot && !plot.in_story ? "other" : "",
                plot && pending.has(plot.id) ? "changed" : "",
                (plot ? plotEdit?.id === id : selected?.id === id) ? "selected" : "",
                plot && drag?.id === id ? "dragging" : "",
                plot && drag?.over === id ? "drop-target" : "",
              ].join(" ")}
              // プロットの行を押して開くのは onItemUp(動かさずに離したとき)
              {...(plot ? grabPlot(id, true) : { onClick: (e: MouseEvent<HTMLElement>) => event && openEvent(event, e) })}
              onMouseEnter={() => plot && setHoverLong(id)}
              onMouseMove={(e) => !drag && show(e, plot ? plotTip(plot) : event ? eventTip(event) : [])}
              onMouseLeave={() => {
                hide();
                setHoverLong(null);
              }}
            >
              {plot && <Ports />}
              <div className="overview-long-name">
                <span className="overview-id">{plot ? `pl${id}` : `ev${id}`}</span>
                {node.item.name}
                {plot && dropHint(id)}
              </div>
              <div className="overview-long-meta">
                {[node.start, node.end].filter(Boolean).map((stamp) => String(stamp).split(" ")[0]).join(" – ")}
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );

  const columns = [
    "var(--timeline-axis)",
    "var(--overview-long)",
    `${tree.lanes * TREE_LANE_WIDTH}px`,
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
            T.overview.parent(
              T.nameId(data?.events.find((one) => one.id === event.parent_event_id)?.name, event.parent_event_id),
            ),
          event.location_name,
          T.overview.importanceLine(event.importance),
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

  /** プロットの右の枠。足すプロットは作品の名だけを出す */
  const renderPlot = (edit: OverviewPlotEdit) => {
    const plot = edit.id === null ? undefined : plotById.get(edit.id);
    const index = edit.id === null ? -1 : plotSteps.findIndex((one) => one.id === edit.id);
    return (
      <PlotPanel
        key={edit.id ?? "new"}
        edit={edit}
        previous={index > 0 ? plotSteps[index - 1] : null}
        next={index >= 0 && index + 1 < plotSteps.length ? plotSteps[index + 1] : null}
        onStep={(step, e) => {
          const target = plotById.get(step.id);
          if (target) openPlot(target, e);
        }}
        lines={
          plot
            ? plotLines(plot).slice(1)
            : [
                data?.story_name ?? "",
                ...(edit.link
                  ? [(edit.link.as === "child" ? T.overview.childOf : T.overview.parentOf)(plotName(edit.link.plot))]
                  : []),
              ]
        }
        error={plotError}
        saving={savingPlot}
        canSave={canSavePlot}
        onChange={(form) => setPlotEdit((p) => (p ? { ...p, form } : p))}
        onSave={() => void savePlot()}
        onDelete={() => edit.id !== null && void removePlot(edit.id)}
        onCreateEpisode={() => edit.id !== null && void createEpisodeOf(edit.id)}
        onClose={closePlot}
        onOpenPage={(e) => leaveTo(`/tables/plot/${edit.id}`, e)}
        onOpenEpisode={(episodeId, e) => leaveTo(`/tables/episode/${episodeId}`, e)}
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
              if (!closePlot() || !discardPending()) return;
              setSelected(null);
              setMessage(null);
              navigate({ story_id: value });
            }}
            title={T.overview.story}
          />
        </div>
        <div className="hint timeline-filter">
          {T.timeline.scale}
          <button
            type="button"
            onClick={() => zoomIn && changeView(zoomIn)}
            disabled={!zoomIn}
            title={T.timeline.zoomIn}
          >
            −
          </button>
          <span className="timeline-zoom">{T.timeline.zoom(view)}</span>
          <button
            type="button"
            onClick={() => zoomOut && changeView(zoomOut)}
            title={T.timeline.zoomOut}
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
        <div className="hint timeline-filter">
          {T.overview.group}
          <ReferenceSelect
            table="social_group"
            value={filter.groupId}
            nullable
            onChange={(value) => changeFilter({ groupId: value })}
            title={T.overview.groupHint}
          />
        </div>
      </div>
      {error && <div className="status error">{error}</div>}
      {message && !error && <div className="status ok">{message}</div>}
      {data && filter.groupId !== null && plots.length === 0 && (
        <div className="status info">
          {T.overview.noGroupPlots(groupLabel(filter.groupId))}{" "}
          <button type="button" onClick={() => changeFilter({ groupId: null })}>
            {T.overview.clearGroup}
          </button>
        </div>
      )}
      {storyId === null ? (
        <div className="status info">{T.overview.pickStory}</div>
      ) : !data || !scope ? (
        !error && <div className="status info">{T.loading}</div>
      ) : (
        <div className="overview-split">
          <div className={`timeline overview ${wiring ? "wiring" : ""}`} style={{ "--timeline-head": `${box.head}px` } as CSSProperties}>
            <div className="timeline-scroll" ref={scrollBoxRef} onScroll={onScroll}>
              <div className="timeline-head" style={{ gridTemplateColumns: columns.join(" ") }}>
                <div className="timeline-corner" />
                <div className="timeline-label">{T.overview.longTerm(longNodes.length)}</div>
                <div className="timeline-label" title={T.overview.counts(plots.length, events.length)}>
                  {T.overview.tree}
                </div>
              </div>
              <div className="timeline-body">
                <TimelineLines scale={scale} ticks={ticks} />
                <TimelineAxis
                  scale={scale}
                  ticks={ticks}
                  calendar={calendar}
                  gapTitle={T.overview.gap}
                  showTip={show}
                  hideTip={hide}
                />
                <div className="timeline-col">{renderLongList()}</div>
                <div className="timeline-col">{renderTree()}</div>
              </div>
            </div>
          </div>
          {plotEdit && renderPlot(plotEdit)}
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
      {/* 丸点から引いている線。札の列と長期の列をまたいで引けるよう、画面の座標で全体に重ねて描く */}
      {wiring && Math.hypot(wiring.dx, wiring.dy) > DRAG_THRESHOLD && (
        <svg className="overview-wire-layer">
          <path
            className={`overview-wire ${wiring.to ? "ready" : ""}`}
            d={`M ${wiring.from.x} ${wiring.from.y} L ${wiring.to?.x ?? wiring.startX + wiring.dx} ${wiring.to?.y ?? wiring.startY + wiring.dy}`}
          />
        </svg>
      )}
      {selected && renderEvent(selected)}
      <Tooltip tip={tip} />
    </div>
  );
  // 時刻の欄(左の枠・プロットを足すモーダル)も、軸と同じ暦で数える
  return <CalendarProvider calendar={calendar}>{content}</CalendarProvider>;
}
