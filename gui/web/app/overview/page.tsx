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
  type KeyboardEvent,
  type MouseEvent,
  type PointerEvent,
} from "react";
import EpisodeChart, { type ChartEpisode } from "@/components/EpisodeChart";
import HoverCard from "@/components/HoverCard";
import Modal from "@/components/Modal";
import PlotPanel, { changedPlotKeys, plotFormDirty, type PlotEdit, type PlotForm } from "@/components/PlotPanel";
import { TimelineAxis, TimelineLines } from "@/components/TimelineAxis";
import ReferenceSelect, { invalidateOptions, useOptions } from "@/components/ReferenceSelect";
import Tooltip, { useTooltip } from "@/components/Tooltip";
import {
  getOverview,
  commitPlots,
  commitPlot,
  deletePlot,
  type OverviewEvent,
  type OverviewPlot,
  type OverviewResponse,
  type Rec,
} from "@/lib/api";
import { PageTitle } from "@/lib/meta";
import { inNewTab, openInNewTab, useOpenPage, type OpenModifiers } from "@/lib/openPage";
import { openPlotEpisode } from "@/lib/plotEpisode";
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
import { shareChapter, useDefaultChapter } from "@/lib/chapter";
import { cardUnder, useReplaceQuery, useScrollBox, useWarnBeforeUnload } from "@/lib/timelinePage";

// 縮尺と詰め方・絞り込みを覚えておく localStorage のキー。話のタイムラインとは別に覚える
const VIEW_STORAGE_KEY = "overview-view";
const FILTER_STORAGE_KEY = "overview-filter";
// 札の行の高さと、行の上下の余白(px)。札は行の高さから余白を引いた太さ(ITEM_HEIGHT)で、余白に親子を結ぶ線を通す
const TREE_LANE_PAD = 6;
const LANE_PX = ITEM_HEIGHT + 2 * TREE_LANE_PAD;
// 根を上から並べる順の重み。プロットを上に寄せ、単独の出来事は重視度(1〜10)の順に下へ置く
const ROOT_RANK = 100;
// 札を描くとき左右に空ける幅(px)。続けて置いた札どうしが接して見えないようにする
const TREE_MARGIN = 2;
// 親子の線が札に付く所の、札の左端からの長さ(px)。上下の丸点もここに置く
const LINK_AT = ITEM_HEIGHT / 2;
// 札の名前が取る長さの上限(px)。これより長い名前は省いて、吹き出しで全部を出す。出来事は数が多いので短くする
const PLOT_LABEL_MAX = 260;
const EVENT_LABEL_MAX = 140;
// 札の帯の最低の長さ(px。左右の TREE_MARGIN を含む)。期間の無い一点の札・ごく短い札もこの長さで描く
const BAR_MIN_PX = 2 * TREE_MARGIN + 10;
// 左右にはみ出した札の終わりの日付を出すのに、名前のほかに見えていてほしい幅(px)
const END_DATE_ROOM = 90;
/** 札の端に出す日付。0 時ちょうどなら日付だけ、それ以外は分まで */
const shortStamp = (stamp: string) => (stamp.endsWith(" 00:00:00") ? stamp.slice(0, -9) : stamp.replace(/:\d\d$/, ""));
// プロットの札に乗せてから、プロットのカードを出すまでの間(ms)
const PLOT_TIP_DELAY = 400;

// groupId(その群れを結んだプロットだけ)はプロットを、minSize は出来事を絞る。
// groupId は章ごとに選び直すので覚えない(別の章で開くと、何も出ないまま絞られて見える)
type Filter = { minSize: number; groupId: number | null };
const DEFAULT_FILTER: Filter = { minSize: 0, groupId: null };

function savedFilter(): Filter {
  try {
    const saved = JSON.parse(localStorage.getItem(FILTER_STORAGE_KEY) ?? "null");
    return {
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
// 掴んだ札。mode は、move が札ごと動かす、start・end が左端・右端を動かして期間を変える。
// out・in はプロットの札の下・上の丸点から線を引く(out は落とした先を子に、in は落とした先を親にする。札は動かさない)。
// over は重ねた先のプロット、blocked は重ねても結べないプロット(結ぶと親子が輪になる)。
// from・to は丸点から引く線の両端(画面の座標)。to は重ねた先の、結んだときに線が付く側の丸点(重ねていなければ null)
type DragMode = "move" | "start" | "end" | "out" | "in";
type Point = { x: number; y: number };
type Drag = {
  id: number;
  mode: DragMode;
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
// 足すプロットの枠は、押した行(lane)に仮の札を出す。仮の札を動かすと枠の時刻も変わる
type OverviewPlotEdit = PlotEdit & { link?: NewLink; lane?: number };
// 仮の札を掴んだ所。mode は札ごと(move)か左端(start)・右端(end)か、range は掴んだときの時刻
type EditMode = "move" | "start" | "end";
type DraftDrag = { mode: EditMode; startX: number; dx: number; range: TimeRange };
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

// 札。プロット(話の付いたプロットは、本文があれば黄、投稿していれば青)と出来事を一つの欄に、親の下の行に子を置いて並べる。key は種類と id(`pl12`・`ev9`)
type Card = { key: string; start: string; end: string | null };
type Node = (Card & { kind: "plot"; item: OverviewPlot }) | (Card & { kind: "event"; item: OverviewEvent });
const plotKey = (id: number) => `pl${id}`;
const eventKey = (id: number) => `ev${id}`;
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

// 札の左右の余白と枠と、名前の後ろの遊び(px。`.timeline-item` の padding・border)
const CARD_CHROME = 2 * 6 + 2 + 4;

/**
 * 札が行に取る最低の長さ(px)。名前を一行で出せる長さで、max より長い名前は省く。
 * 帯は期間の長さで描き、期間がこれより短い札は名前を帯の右へはみ出して出すので、行はこの長さだけ取っておく
 */
function labelLength(id: string, name: string | null | undefined, max: number): number {
  return Math.min(max, Math.ceil(textWidth(`${id} `, true) + textWidth(name ?? "", false)) + CARD_CHROME) + 2 * TREE_MARGIN;
}
/** プロットの札の id の字。話の題はプロットの名前なので題は足さず、話の id だけを並べる(`pl12,ep5`) */
const plotLabelId = (plot: OverviewPlot) => (plot.episode_id === null ? plotKey(plot.id) : `${plotKey(plot.id)},ep${plot.episode_id}`);
const plotMinLength = (plot: OverviewPlot) => labelLength(plotLabelId(plot), plot.name, PLOT_LABEL_MAX);
const nodeMinLength = (node: Node) =>
  node.kind === "plot" ? plotMinLength(node.item) : labelLength(eventKey(node.item.id), node.item.name, EVENT_LABEL_MAX);
// 札の置き場所。at は軸に沿った左端(px)、bar は描く帯の長さ(期間)、length は名前のはみ出しも含めて行に取る長さ、lane は上から数えた行
type PlacedCard<T extends Card> = { item: T; at: number; bar: number; length: number; lane: number };
/**
 * 名前が帯に収まらない札が行に取る長さ(px)。名前は帯のすぐ右(LABEL_GAP 空けて)から出す。label は {@link labelLength} の長さ
 */
const LABEL_GAP = 4;
const reachOf = (bar: number, label: number) => (bar >= label ? bar : bar + LABEL_GAP + label - CARD_CHROME);
/** 期間 start〜end(日)の帯の長さ(px)。終わりが無い・ごく短い札は {@link BAR_MIN_PX} */
const barOf = (scale: Scale, start: number, end: number | null) =>
  Math.max(BAR_MIN_PX, end === null ? 0 : scale.toX(end) - scale.toX(start));
// 札が取る左端・右端(px)。終わりと次の始まりが同じ時刻の札は、同じ行に隙間なく続けて置く(描くときに左右を TREE_MARGIN ずつ空ける)
type Extent = { from: number; to: number };
type Tree<T extends Card> = { placed: PlacedCard<T>[]; lanes: number };
// 親から子へ縦に下りる線。at は軸に沿った位置、top・bottom は親と子の行(この間の行の at に札を置くと線を隠す)
type Joint = { at: number; top: number; bottom: number };

/**
 * 札を行に振り分ける。札を一枚ずつ、親子の木をたどる順(根は rank の大きい順、同じなら時刻の早い順。子も同じ順)に、
 * 置ける一番上の行へ置く。子は親より下の行に置く。置ける行は、その札の期間にほかの札が無く、すでに引いた親子の縦の線を隠さない行。
 * 札ごとに置くので、ほかの時期にだけ札のある行も使え、行が空いたまま残らない。
 * 置き場所は時刻だけで決まり、スクロールしても変わらない
 */
function packTree<T extends Card>(
  items: T[],
  parentOf: (item: T) => string | null,
  rank: (item: T) => number,
  minLength: (item: T) => number,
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
  const byLane: Extent[][] = [];
  const joints: Joint[] = [];
  const placed: PlacedCard<T>[] = [];
  const seen = new Set<string>();
  const free = (lane: number, { from, to }: Extent) => !(byLane[lane] ?? []).some((other) => other.from < to && from < other.to);
  /** 札を minLane から下で置ける一番上の行に置き、その札の子孫も置く。返すのは札の置き場所 */
  const put = (item: T, minLane: number): PlacedCard<T> => {
    seen.add(item.key);
    const { start, end } = clipped(item.start, item.end, bounds, calendar);
    const from = scale.toX(start);
    const bar = barOf(scale, start, end);
    const length = reachOf(bar, minLength(item));
    const span = { from, to: from + length };
    const crossing = joints.filter((joint) => from <= joint.at && joint.at <= span.to);
    let lane = minLane;
    while (!free(lane, span) || crossing.some((joint) => joint.top < lane && lane < joint.bottom)) lane++;
    (byLane[lane] ??= []).push(span);
    const card = { item, lane, at: from, bar, length };
    placed.push(card);
    for (const child of children.get(item.key) ?? []) {
      if (seen.has(child.key)) continue;
      const sub = put(child, lane + 1);
      joints.push({ at: sub.at + LINK_AT, top: lane, bottom: sub.lane });
    }
    return card;
  };
  for (const item of timed) if (isRoot(item)) put(item, 0);
  // 親をたどると輪になる札は根から届かないので、残りを根として置く
  for (const item of timed) if (!seen.has(item.key)) put(item, 0);
  return { placed, lanes: Math.max(1, ...placed.map((one) => one.lane + 1)) };
}

/**
 * プロットの札の上下の丸点。下(out)から引いた線を落とした先を子に、上(in)からなら親にする。
 * 親子の線が付く所(札の左端から LINK_AT)に置く。丸点は札の名前の前の貼り付く枠(`.overview-port-anchor`。札の枠 1px と余白 6px の内側)に置く
 */
function Ports() {
  const style = { left: LINK_AT - TREE_MARGIN - 5 - 7 };
  return (
    <>
      <span className="overview-port in" data-port="in" style={style} />
      <span className="overview-port out" data-port="out" style={style} />
    </>
  );
}

const laneTop = (lane: number) => lane * LANE_PX + TREE_LANE_PAD;
const laneBottom = (lane: number) => (lane + 1) * LANE_PX - TREE_LANE_PAD;
/** 軸に沿った位置 along と行の向きの位置 across の点を順に結ぶ、SVG の線 */
const pathOf = (points: [along: number, across: number][]) =>
  points.map(([along, across], i) => `${i === 0 ? "M" : "L"} ${along} ${across}`).join(" ");

/**
 * 親の札の下から子の札の上へ、行の間の余白で折れる線。
 * 子がすぐ下より下の行にあれば、縦の線は間の行が空いた所に通す。そこが親の期間の外なら、親のすぐ下の余白で横に折ってから渡る
 */
function treeLinks<T extends Card>(
  placed: PlacedCard<T>[],
  parentOf: (item: T) => string | null,
  otherParentsOf: (item: T) => string[],
) {
  const byId = new Map(placed.map((one) => [one.item.key, one]));
  // 行ごとの札の左端・右端。親子の線が、間の行の札を横切らない所を探すのに使う
  const byLane = new Map<number, PlacedCard<T>[]>();
  for (const one of placed) byLane.set(one.lane, [...(byLane.get(one.lane) ?? []), one]);
  const clear = (from: number, to: number, at: number) => {
    for (let lane = from; lane < to; lane++)
      if ((byLane.get(lane) ?? []).some((one) => one.at + TREE_MARGIN <= at && at <= one.at + one.length - TREE_MARGIN))
        return false;
    return true;
  };
  /** 札を置いた親(一つ目の親)への線。子は親のすぐ下の行より下にある */
  const placedLink = (parent: PlacedCard<T>, child: PlacedCard<T>) => {
    const a2 = child.at + LINK_AT;
    // 親から下りる線は、親の帯の下から出す(はみ出した名前の下からは出さない)
    const [low, high] = [parent.at + Math.min(4, parent.bar / 2), parent.at + Math.max(parent.bar - 4, parent.bar / 2)];
    const near = Math.min(Math.max(a2, parent.at + LINK_AT), high);
    const between = [...Array(Math.max(0, child.lane - parent.lane - 1)).keys()].flatMap(
      (i) => byLane.get(parent.lane + 1 + i) ?? [],
    );
    const across =
      [near, ...between.flatMap((one) => [one.at, one.at + one.length])]
        .sort((a, b) => Number(b >= low && b <= high) - Number(a >= low && a <= high) || Math.abs(a - a2) - Math.abs(b - a2))
        .find((at) => clear(parent.lane + 1, child.lane, at)) ?? near;
    const [c1, c2] = [laneBottom(parent.lane), laneTop(child.lane)];
    const cm = c2 - TREE_LANE_PAD;
    const out = Math.min(Math.max(across, low), high);
    const d =
      out === across
        ? pathOf([[across, c1], [across, cm], [a2, cm], [a2, c2]])
        : pathOf([[out, c1], [out, c1 + TREE_LANE_PAD], [across, c1 + TREE_LANE_PAD], [across, cm], [a2, cm], [a2, c2]]);
    return { key: `${parent.item.key}-${child.item.key}`, parent: parent.item.key, child: child.item.key, d, other: false };
  };
  /** ほかの親への線(点線)。親が子より下・同じ行にあれば、親の上から子の上の余白へ回り込む */
  const otherLink = (parent: PlacedCard<T>, child: PlacedCard<T>) => {
    if (parent.lane < child.lane) return { ...placedLink(parent, child), other: true };
    const [a1, a2] = [parent.at + LINK_AT, child.at + LINK_AT];
    const [c1, c2] = [laneTop(parent.lane), laneTop(child.lane)];
    const cm = c2 - TREE_LANE_PAD;
    const d = pathOf([[a1, c1], [a1, cm], [a2, cm], [a2, c2]]);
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
  // viewport は縮尺を決める幅(右の枠を開いても変わらない)、height は札の欄の見える高さ
  const { box, scrollRef, scrollBoxRef } = useScrollBox(".overview-split");
  const [screen, setScreen] = useState(0);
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
  const [draftDrag, setDraftDrag] = useState<DraftDrag | null>(null);
  // マウスを乗せている札(key)。その札の親子の線と、線の先の札を目立たせる
  const [hoverKey, setHoverKey] = useState<string | null>(null);
  // マウスを乗せているプロットの札の、プロットの行を出すカード。x・y はマウスの画面の座標。
  // カードは線の先の札を隠すので、乗せてすぐには出さず、少し留めたら出す(ready)
  const [plotTip, setPlotTip] = useState<{ x: number; y: number; id: number; ready: boolean } | null>(null);
  const plotTipId = plotTip?.id ?? null;
  useEffect(() => {
    if (plotTipId === null) return;
    const timer = window.setTimeout(
      () => setPlotTip((t) => (t?.id === plotTipId ? { ...t, ready: true } : t)),
      PLOT_TIP_DELAY,
    );
    return () => window.clearTimeout(timer);
  }, [plotTipId]);
  const openPage = useOpenPage();
  const scrolledFor = useRef<number | null>(null);
  // 軸を組み直す前に画面の左端にあった時刻。組み直しても、同じ時刻を左端に置き直す
  const keepDay = useRef<number | null>(null);
  const { tip, show, hide: hideTip } = useTooltip();
  const hide = () => {
    hideTip();
    setPlotTip(null);
  };
  /** プロットの札の上でマウスを動かしたら、カードの位置を追わせる。カードは乗せてから PLOT_TIP_DELAY 経てば出す */
  const followPlot = (e: MouseEvent, id: number) => {
    const { clientX: x, clientY: y } = e;
    setPlotTip((t) => ({ x, y, id, ready: t?.id === id && t.ready }));
  };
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
  // 群れの名前。絞り込みの知らせと、プロットのカードに出す
  const groupOptions = useOptions("social_group");
  const groupLabel = (id: number) => T.nameId(groupOptions.find((o) => o.id === id)?.label ?? null, id);
  useDefaultChapter(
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
        (plot) => filter.groupId === null || plot.social_group_ids.includes(filter.groupId),
      ),
    [shown, filter],
  );
  // プロットの枠の前後のボタンで移る順。札と同じく溜めた変更を当てた時刻の順で、時刻の無いものは後ろに id 順
  const plotSteps = useMemo(() => {
    const at = (plot: OverviewPlot) => dayOf(plot.start, calendar) ?? Infinity;
    return [...plots].sort((a, b) => at(a) - at(b) || a.id - b.id);
  }, [plots, calendar]);
  const events = useMemo(
    () => (data?.events ?? []).filter((event) => event.character_ids.length >= filter.minSize),
    [data, filter],
  );
  const names = useMemo(
    () => new Map((data?.characters ?? []).map((character) => [character.id, character.name ?? `#${character.id}`])),
    [data],
  );
  const characterName = useCallback((id: number) => names.get(id) ?? `#${id}`, [names]);
  // 下のグラフに並べる、章の話。溜めた変更を当てた時刻の順
  const chartEpisodes = useMemo((): ChartEpisode[] => {
    const letters = new Map(episodes.map((episode) => [episode.id, episode.letters]));
    return plotSteps.flatMap((plot) =>
      plot.episode_id === null || !plot.in_story
        ? []
        : [
            {
              id: plot.episode_id,
              plotId: plot.id,
              title: plot.name,
              period: T.span(plot.start, plot.end) || plot.start,
              storyId: plot.story_id,
              storyName: storyNames.get(plot.story_id) ?? T.nameId(null, plot.story_id),
              letters: letters.get(plot.episode_id) ?? 0,
              characterIds: plot.character_ids,
            },
          ],
    );
  }, [plotSteps, episodes, storyNames]);
  // 子を持つ出来事(企て)
  const parentIds = useMemo(
    () => new Set((data?.events ?? []).map((event) => event.parent_event_id).filter((id) => id != null)),
    [data],
  );
  // 札の欄に並べる札。出来事は結んだ話(`episode_event` の早い方)のプロットの子、話に結んでいなければ親の出来事の子。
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
  const tree: Tree<Node> = useMemo(() => {
    if (!scale || !bounds) return { placed: [], lanes: 1 };
    const rank = (node: Node) => (node.kind === "event" ? node.item.importance : ROOT_RANK);
    return packTree(nodes, parentKeys, rank, nodeMinLength, scale, bounds, calendar);
  }, [nodes, parentKeys, scale, bounds, calendar]);
  const ticks = useMemo(
    () => (scale ? axisTicksOf(scale, spans, view.squeeze, screen, box.viewport, calendar) : []),
    [scale, spans, view.squeeze, screen, box.viewport, calendar],
  );
  // 読み込んだら、章の最初の話(無ければ最初のプロット)が画面の左の方に来るようにスクロールする
  useLayoutEffect(() => {
    const element = scrollRef.current;
    const first = data?.episodes.find((episode) => episode.in_story) ?? data?.plots.find((plot) => plot.in_story);
    if (!element || !scale || !first || storyId === null || scrolledFor.current === storyId) return;
    scrolledFor.current = storyId;
    element.scrollLeft = Math.max(0, scale.toX(dayOf(first.start, calendar) ?? 0) - box.viewport / 4);
  }, [data, scale, storyId, box.viewport, calendar, scrollRef]);

  // 画面の幅が変わって縮尺の px が変わったら(右の枠を開いたときなど)、前の縮尺で左端にあった時刻を左端に置き直す
  const scaleRef = useRef(scale);
  useLayoutEffect(() => {
    const previous = scaleRef.current;
    scaleRef.current = scale;
    const element = scrollRef.current;
    if (!element || !scale) return;
    if (keepDay.current === null && previous && previous.pxPerDay !== scale.pxPerDay && previous.width > 0)
      keepDay.current = previous.fromX(element.scrollLeft);
    if (keepDay.current === null) return;
    element.scrollLeft = scale.toX(keepDay.current);
    keepDay.current = null;
  }, [scale, scrollRef]);

  // 時間の軸の上か、札の欄が縦にスクロールしないあいだは、ホイールの縦の回しで横へ送る(Shift を押さずに時間を進められる)
  useEffect(() => {
    const element = scrollRef.current;
    if (!element) return;
    const onWheel = (e: WheelEvent) => {
      if (e.shiftKey || e.ctrlKey || Math.abs(e.deltaX) >= Math.abs(e.deltaY)) return;
      const onAxis = e.target instanceof Element && e.target.closest(".timeline-axis");
      if (!onAxis && element.scrollHeight > element.clientHeight) return;
      e.preventDefault();
      element.scrollLeft += e.deltaY;
    };
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, [scrollRef, data]);

  // 札の欄の見えている横の範囲(px)。左右にはみ出した札の端に、始まり・終わりの日付を出すのに使う
  const [visible, setVisible] = useState({ left: 0, width: 0 });
  const measureVisible = useCallback(() => {
    const element = scrollRef.current;
    if (element)
      setVisible((v) =>
        v.left === element.scrollLeft && v.width === element.clientWidth ? v : { left: element.scrollLeft, width: element.clientWidth },
      );
  }, [scrollRef]);
  // 右の枠を開くと、縮尺は変えずに見える幅だけが狭まるので、大きさも測り直す
  useEffect(() => {
    const element = scrollRef.current;
    if (!element) return;
    measureVisible();
    const observer = new ResizeObserver(measureVisible);
    observer.observe(element);
    return () => observer.disconnect();
  }, [scrollRef, measureVisible, data]);

  const onScroll = () => {
    const element = scrollRef.current;
    measureVisible();
    if (!element || box.viewport === 0) return;
    setScreen(Math.floor(element.scrollLeft / box.viewport));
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

  /** プロットの枠を閉じる。書きかけがあれば捨ててよいかを尋ね、捨てないなら false。
   * 名前・本文・場所・人物のどれもまだ無い足すプロットは、仮の札を動かしただけなので尋ねない */
  const closePlot = () => {
    const draft = plotEdit?.id === null ? plotEdit.form : null;
    const blankDraft =
      !!draft &&
      !draft.name.trim() &&
      !draft.text.trim() &&
      draft.location_id === null &&
      draft.character_ids.length === 0 &&
      draft.mentioned_character_ids.length === 0;
    if (plotDirty && !blankDraft && !window.confirm(T.overview.confirmDiscardPlot)) return false;
    setPlotEdit(null);
    setPlotError(null);
    return true;
  };

  /**
   * 押したプロット(話の付いたプロットも)を、名前・時刻・場所・人物・本文を直す右の枠に開く。時刻は溜めた変更を当てた値。
   * 返すのは、そのプロットが右の枠に開いているか(新しいタブに開いた・書きかけを捨てなかったなら false)
   */
  const openPlot = (plot: OverviewPlot, e: OpenModifiers): boolean => {
    if (inNewTab(e)) {
      openInNewTab(`/tables/plot/${plot.id}`);
      return false;
    }
    if (plotEdit?.id === plot.id) return true;
    if (!closePlot()) return false;
    const shownPlot = plotById.get(plot.id) ?? plot;
    const form: PlotForm = {
      name: plot.name,
      text: plot.text,
      start: shownPlot.start,
      end: shownPlot.end,
      location_id: plot.location_id,
      character_ids: plot.character_ids,
      mentioned_character_ids: plot.mentioned_character_ids,
    };
    setPlotEdit({ id: plot.id, episodeId: plot.episode_id, saved: form, form });
    return true;
  };

  /** 下のグラフで押した話のプロットを右の枠に開き、札の欄をその札が見える所まで送る */
  const openFromChart = (id: number, e: OpenModifiers) => {
    const plot = plotById.get(id);
    if (!plot || !openPlot(plot, e)) return;
    const card = tree.placed.find((one) => one.item.key === plotKey(id));
    if (!card) return;
    scrollRef.current?.scrollTo({
      left: Math.max(0, card.at - box.viewport / 4),
      top: Math.max(0, laneTop(card.lane) - box.height / 3),
      behavior: "smooth",
    });
  };

  /** 札の欄の空いた所を押したら、その時刻に話の付かないプロットを足す枠を出す */
  const onPlotTrackClick = (e: MouseEvent<HTMLDivElement>) => {
    // 線のボタンを出しているときは、空いた所を押したらボタンを閉じるだけにする
    if (link) return setLink(null);
    addPlotAt(e.clientX, e.clientY, e.currentTarget);
  };

  /**
   * 札の欄(track)の画面の位置 (clientX, clientY) に、話の付かないプロットを足す枠と仮の札を出す。時刻は横の位置、仮の札の行は縦の位置。
   * newLink があれば、保存するときにその親子も結ぶ
   */
  const addPlotAt = (clientX: number, clientY: number, track: HTMLElement, newLink?: NewLink) => {
    if (!scale || storyId === null || !closePlot()) return;
    hide();
    setMessage(null);
    const box = track.getBoundingClientRect();
    const day = snapDay(scale.fromX(clientX - box.left), scale.pxPerDay, calendar);
    const lane = Math.max(0, Math.floor((clientY - box.top) / LANE_PX));
    const form: PlotForm = {
      name: "",
      text: "",
      start: formatStamp(fromDayNumber(day, calendar)),
      end: null,
      location_id: null,
      character_ids: [],
      mentioned_character_ids: [],
    };
    setPlotEdit({ id: null, episodeId: null, saved: form, form, link: newLink, lane });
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

  /** プロットの枠の名前・時刻・場所・人物・本文を書く。足すプロットは選んだ章の作品に足す。
   * 時刻を書いたら、そのプロットに溜めてあった時刻の変更は外す(親の変更は残す) */
  const savePlot = async () => {
    if (!plotEdit || !canSavePlot || storyId === null) return;
    const { id, form, saved, link: newLink } = plotEdit;
    const { start } = form;
    const moved = form.start !== saved.start || form.end !== saved.end;
    // 時刻は暦を直して両端を一緒に書くので、ほかの欄とは分けて渡す
    const others = Object.fromEntries(
      changedPlotKeys(plotEdit)
        .filter((key) => key !== "start" && key !== "end")
        .map((key) => [key, form[key]]),
    );
    await withPlotSaving(async () => {
      const write =
        id === null
          ? toStoryCalendar(
              {
                story_id: storyId,
                ...others,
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
                ...others,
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
        // 軸は画面の幅まで伸びるので、章の期間の外も押せる。外に足したプロットは読み直しても出ないので、そう知らせる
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

  /**
   * プロットの話のページへ移る。札の話は古いことがあるので db を読み直し、話があればそれを開き、無ければ作ってから開く
   * (題・時刻はプロットのもの)。別タブで開いたときは読み直して、作った話を札と枠に映す
   */
  const goToEpisode = (plotId: number, e: OpenModifiers) => {
    if (!inNewTab(e)) {
      if (plotDirty && !window.confirm(T.overview.confirmDiscardPlot)) return;
      if (pendingCount > 0 && !window.confirm(T.timeline.confirmDiscard(pendingCount))) return;
    }
    void withPlotSaving(async () => {
      const episode = await openPlotEpisode(plotId, e, (href) => openPage(href));
      if (episode.created) invalidateOptions("episode");
      if (!inNewTab(e)) return;
      setData(await reread());
      setPlotEdit((p) => (p?.id === plotId ? { ...p, episodeId: episode.id } : p));
      if (episode.created) setMessage(T.overview.createdEpisode(T.nameId(plotEdit?.saved.name, episode.id)));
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

  /** 横に dx px 動かしたら、時刻 stamp が何日ずれるか(刻みに丸める)。詰めた帯の上では一気に日が進む */
  const daysAt = (stamp: string, dx: number) => {
    const at = dayOf(stamp, calendar);
    if (!scale || scale.pxPerDay === 0 || at === null) return 0;
    const steps = dragSteps(view, calendar);
    return Math.round((scale.fromX(scale.toX(at) + dx) - at) * steps) / steps;
  };

  /** 札を mode の所で掴んで横に dx px 動かしたあとの時刻。動かしていない(しきい値の内)・時刻が変わらないなら null */
  const shiftedRange = (range: TimeRange, mode: EditMode, dx: number): TimeRange | null => {
    if (Math.abs(dx) <= DRAG_THRESHOLD) return null;
    const at = (stamp: string) => dayOf(stamp, calendar) ?? 0;
    const shift = (stamp: string, days: number) => shiftDays(stamp, days, calendar) ?? stamp;
    if (mode === "move") {
      const days = daysAt(range.start, dx);
      return days === 0 ? null : { start: shift(range.start, days), end: range.end && shift(range.end, days) };
    }
    if (mode === "start") {
      // 始まりは終わりを越えない。越えたら終わりの時刻の一点にする
      const end = range.end ?? range.start;
      const start = shift(range.start, daysAt(range.start, dx));
      return at(start) >= at(end) ? { start: end, end: null } : { start, end };
    }
    // 終わりは始まりより前にしない。始まりまで縮めたら一点にする
    const base = range.end ?? range.start;
    const end = shift(base, daysAt(base, dx));
    return at(end) <= at(range.start) ? { start: range.start, end: null } : { start: range.start, end };
  };

  /** 掴んで動かしている札の、動かしたあとの時刻。動かしていない・別のプロットに重ねている・線を引いているなら null */
  const draggedRange = (range: TimeRange, d: Drag | null): TimeRange | null =>
    !d || d.mode === "out" || d.mode === "in" || d.over !== null ? null : shiftedRange(range, d.mode, d.dx);

  /** 仮の札を掴む。左端・右端の帯(data-edge)なら期間を、それ以外は札ごと時刻を動かす */
  const onDraftDown = (e: PointerEvent<HTMLElement>) => {
    if (e.button !== 0 || !plotEdit || plotEdit.id !== null) return;
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    hide();
    setLink(null);
    const { edge } = (e.target as HTMLElement).dataset;
    const mode: EditMode = edge === "start" || edge === "end" ? edge : "move";
    setDraftDrag({ mode, startX: e.clientX, dx: 0, range: { start: plotEdit.form.start, end: plotEdit.form.end } });
  };

  /** 仮の札を離したら、動かした時刻を枠の始まり・終わりに入れる(保存は枠の Save) */
  const onDraftUp = (e: PointerEvent<HTMLElement>) => {
    if (!draftDrag) return;
    const range = shiftedRange(draftDrag.range, draftDrag.mode, e.clientX - draftDrag.startX);
    setDraftDrag(null);
    if (range) setPlotEdit((p) => (p && p.id === null ? { ...p, form: { ...p.form, start: range.start, end: range.end } } : p));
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

  /** 指の下のプロットの札。blocked(結ぶと親子が輪になるプロット)は除く */
  const plotUnder = (x: number, y: number, blocked: Set<number>) =>
    cardUnder(x, y, ".overview-tree .overview-plot[data-id]", blocked);

  /** 指の下が札の欄の空いた所(札の上でない)なら、札の欄 */
  const emptyTrackUnder = (x: number, y: number) => {
    const under = document.elementsFromPoint(x, y);
    const track = under.find((el) => el.matches(".overview-tree"));
    return track instanceof HTMLElement && !under.some((el) => el.closest(".timeline-item")) ? track : null;
  };

  /**
   * プロットの札を掴む。左端・右端の帯(data-edge)を掴んだら期間を、上下の丸点(data-port)を掴んだら親子の線を、
   * それ以外は札ごと時刻を動かす。子にするプロットに、その子孫は親として結べない
   */
  const onItemDown = (e: PointerEvent<HTMLElement>, id: number) => {
    if (e.button !== 0 || applying) return;
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    hide();
    setLink(null);
    const { edge, port } = (e.target as HTMLElement).dataset;
    const mode: DragMode = port === "out" || port === "in" ? port : edge === "start" || edge === "end" ? edge : "move";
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
      // 札の欄の空いた所で離したら、そこにプロットを足す枠を出す(保存すると、線を引いた向きに親子を結ぶ)
      const track = emptyTrackUnder(e.clientX, e.clientY);
      if (track) addPlotAt(e.clientX, e.clientY, track, { plot: plot.id, as: d.mode === "out" ? "child" : "parent" });
      return;
    }
    // Ctrl(⌘)を押しながらなら、行のページを別タブで開く
    if (Math.abs(d.dx) <= DRAG_THRESHOLD && Math.abs(d.dy) <= DRAG_THRESHOLD) return openPlot(plot, e);
    // 重ねた札を一つ目の親にして、その下に置く。ほかの親はそのまま残す
    if (d.over !== null) return stagePlot(plot.id, { parents: [d.over, ...plot.parent_plot_ids.filter((id) => id !== d.over)] });
    const range = draggedRange({ start: plot.start, end: plot.end }, d);
    if (range && !sameRange(range, plot)) stagePlot(plot.id, { range });
  };

  /** 札を掴んでいるあいだ、札を動かしたあとの時刻の所に描く。返すのは左端・帯の長さと、動かしたあとの時刻 */
  const dragPreview = (id: number, range: TimeRange) => {
    if (!scale || drag?.id !== id) return null;
    const moved = draggedRange(range, drag);
    if (!moved) return null;
    const start = dayOf(moved.start, calendar) ?? 0;
    return { at: scale.toX(start), bar: barOf(scale, start, dayOf(moved.end, calendar)), range: moved };
  };

  // 丸点から線を引いているあいだの掴み
  const wiring = drag && isWire(drag.mode) ? drag : null;
  const plotName = (id: number) => plotById.get(id)?.name || `#${id}`;
  /** 掴んでいる札を別のプロットに重ねているとき、離すとどう結ぶか */
  const dropHint = (id: number) =>
    drag?.id === id &&
    drag.over !== null && (
      <span className="timeline-target">
        {" "}
        → {(drag.mode === "out" ? T.overview.parentOf : T.overview.childOf)(plotName(drag.over))}
      </span>
    );

  /** プロットの札を掴んで動かす口 */
  const grabPlot = (id: number) => ({
    onPointerDown: (e: PointerEvent<HTMLElement>) => onItemDown(e, id),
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

  /** 札の左端・右端の掴む所 */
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
    T.overview.size(event.character_ids.length),
    event.character_ids.map((id) => names.get(id)).join(", "),
  ];
  const eventTip = (event: OverviewEvent) => (parentIds.has(event.id) ? [T.overview.arc, ...eventLines(event)] : eventLines(event));

  /** マウスを乗せたプロットの札に出すカード。プロットの行(溜めた変更を当てた値)を、名前と値の並びと本文で出す。親子は札の線で見えるので出さない */
  const renderPlotCard = (plot: OverviewPlot) => {
    const characterList = (ids: number[]) => ids.map((id) => names.get(id) ?? `#${id}`).join(", ");
    const props: [string, string | null][] = [
      [T.overview.card.period, T.span(plot.start, plot.end) || plot.start],
      [T.overview.card.story, storyLabel(plot.story_id)],
      [
        T.overview.card.episode,
        plot.episode_id === null
          ? null
          : `ep${plot.episode_id} · ${T.overview.card.episodeState(plot.episode_posted, plot.episode_written)}`,
      ],
      [T.overview.plotLocation, plot.location_name],
      [T.overview.plotCharacters, characterList(plot.character_ids)],
      [T.overview.plotMentioned, characterList(plot.mentioned_character_ids)],
      [T.overview.card.groups, plot.social_group_ids.map(groupLabel).join(", ")],
    ];
    return (
      <div className="overview-plot-card">
        <div className="overview-plot-card-title">
          <span className="overview-id">pl{plot.id}</span>
          {plot.name || T.overview.card.noName}
        </div>
        <dl>
          {props
            .filter(([, value]) => value)
            .map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
        </dl>
        <div className={`overview-plot-card-text ${plot.text.trim() ? "" : "empty"}`}>
          {plot.text.trim() || T.overview.card.noText}
        </div>
      </div>
    );
  };
  /** 札の置き場所(行と左端・帯の長さ)。左右を TREE_MARGIN ずつ空ける */
  const cardStyle = (lane: number, at: number, bar: number): CSSProperties => ({
    left: at + TREE_MARGIN,
    top: laneTop(lane),
    width: bar - 2 * TREE_MARGIN,
    height: ITEM_HEIGHT,
  });
  /** 札の名前の幅の上限(px)。帯が長ければ帯の中、名前が帯に収まらなければ帯の右に max まで */
  const textStyle = (bar: number, max: number): CSSProperties => ({
    maxWidth: Math.max(bar - 2 * TREE_MARGIN - CARD_CHROME, max - CARD_CHROME),
  });
  /** 名前が帯に収まらない札か。名前を帯の外の右に出す(`.outside`) */
  const labelOutside = (bar: number, label: number) => bar < label;

  /**
   * 札の欄。プロット(緑。話の付いたプロットは、本文があれば黄、投稿していれば青)の下の行に子のプロット、話の下の行に結んだ出来事(灰)を置き、親子の線を引く。
   * プロットは札ごと・左端・右端を動かして時刻を変え(話の付いたプロットなら話の時刻も)、上下の丸点から線を引いて親子を結び、
   * プロットどうしの線を押して外す。プロットを押すと右の枠、出来事を押すと読むだけのモーダルを開く。空いた所を押すとプロットを足す
   */
  const renderTree = () => {
    const { placed, lanes } = tree;
    const links = treeLinks(placed, parentKeys, otherParentKeys);
    // 線を目立たせる札。乗せている札、無ければ開いている札
    const lit = hoverKey ?? (plotEdit?.id != null ? plotKey(plotEdit.id) : selected ? eventKey(selected.id) : null);
    const isLit = (one: { parent: string; child: string }) => lit !== null && (one.parent === lit || one.child === lit);
    // 目立たせた線の先の札(親と子。ほかの親との点線の先も)
    const related = new Set(
      links.flatMap((one) => (one.parent === lit ? [one.child] : one.child === lit ? [one.parent] : [])),
    );
    /** 札をキーボードで選んで開く口(Tab で移り、Enter・Space で開く) */
    const keyOpen = (label: string, open: (e: OpenModifiers) => void) => ({
      tabIndex: 0,
      role: "button",
      "aria-label": label,
      onKeyDown: (e: KeyboardEvent<HTMLElement>) => {
        if (e.key !== "Enter" && e.key !== " ") return;
        e.preventDefault();
        open(e);
      },
    });
    const isPlotKey = (key: string) => key.startsWith("pl");
    const plotIdOf = (key: string) => Number(key.slice(2));
    const width = scale?.width ?? 0;
    // 行が少なくても見える高さいっぱいに広げ、下の空いた所も押してプロットを足せるようにする
    const draftLane = plotEdit?.id === null ? (plotEdit.lane ?? 0) : -1;
    const height = Math.max(Math.max(lanes, draftLane + 1) * LANE_PX + TREE_LANE_PAD, box.height);
    const target = (range: TimeRange) => (
      <span className="timeline-target"> → {T.span(range.start, range.end) || range.start}</span>
    );

    /**
     * 札の帯が見えている所の左右からはみ出していれば、はみ出した側の日付。始まりは名前の前(見えている所の左端)に、
     * 終わりは見えている所の右端に出す。label は名前の長さで、終わりは名前と重ならないだけの幅が見えているときだけ出す
     */
    const clippedDates = (start: string, end: string | null, at: number, bar: number, label: number) => {
      if (visible.width === 0) return { start: null, end: null };
      const [from, to] = [at + TREE_MARGIN, at + bar - TREE_MARGIN];
      const right = visible.left + visible.width;
      const shown = Math.min(to, right) - Math.max(from, visible.left);
      return {
        start: from < visible.left ? shortStamp(start) : null,
        end: end !== null && to > right && shown > label + END_DATE_ROOM ? shortStamp(end) : null,
        // 終わりの日付を置く、札の右端から見えている所の右端までの長さ
        endInset: to - right,
      };
    };
    const startDate = (date: string | null) => date && <span className="overview-date start">{date}</span>;
    const endDate = (dates: { end: string | null; endInset?: number }) =>
      dates.end && (
        <span className="overview-date end" style={{ right: (dates.endInset ?? 0) + 4 }}>
          {dates.end}
        </span>
      );

    const renderPlot = (plot: OverviewPlot, at: number, bar: number, lane: number) => {
      const preview = dragPreview(plot.id, plot);
      const dragging = drag?.id === plot.id;
      const [shownAt, shownBar] = preview ? [preview.at, preview.bar] : [at, bar];
      const outside = labelOutside(shownBar, plotMinLength(plot));
      const dates = outside
        ? { start: null, end: null }
        : clippedDates(preview?.range.start ?? plot.start, preview ? preview.range.end : plot.end, shownAt, shownBar, plotMinLength(plot));
      return (
        <div
          key={plotKey(plot.id)}
          data-id={plot.id}
          className={[
            "timeline-item",
            "overview-plot",
            plot.episode_posted ? "posted" : plot.episode_written ? "unposted" : "",
            plot.end ? "" : "point",
            outside ? "outside" : "",
            plot.in_story ? "" : "overview-other-plot",
            plotEdit?.id === plot.id ? "selected" : "",
            related.has(plotKey(plot.id)) ? "related" : "",
            dragging ? "dragging" : "",
            drag?.over === plot.id ? "drop-target" : "",
            pending.has(plot.id) ? "changed" : "",
            applying && pending.has(plot.id) ? "saving" : "",
          ].join(" ")}
          style={cardStyle(lane, shownAt, shownBar)}
          {...grabPlot(plot.id)}
          {...keyOpen(T.nameId(plot.name, plot.id), (e) => openPlot(plot, e))}
          // 下の欄へ届くと、プロットを足すモーダルが出てしまう
          onClick={(e) => e.stopPropagation()}
          onMouseEnter={() => setHoverKey(plotKey(plot.id))}
          onMouseMove={(e) => !drag && followPlot(e, plot.id)}
          onMouseLeave={() => {
            hide();
            setHoverKey(null);
          }}
        >
          {edges}
          {/* 丸点は名前と一緒に画面の左端に残し、始まりが左に隠れた札からも線を引けるようにする */}
          <span className="overview-port-anchor">
            <Ports />
          </span>
          <span className="timeline-text" style={textStyle(shownBar, PLOT_LABEL_MAX)}>
            {startDate(dates.start)}
            <span className="overview-id">{plotLabelId(plot)}</span>
            {plot.name}
            {preview && target(preview.range)}
            {dropHint(plot.id)}
          </span>
          {endDate(dates)}
        </div>
      );
    };

    const renderEvent = (event: OverviewEvent, at: number, bar: number, lane: number) => {
      const label = labelLength(eventKey(event.id), event.name, EVENT_LABEL_MAX);
      const outside = labelOutside(bar, label);
      const dates = outside ? { start: null, end: null } : clippedDates(event.start, event.end, at, bar, label);
      return (
      <div
        key={eventKey(event.id)}
        className={[
          "timeline-item",
          "overview-event",
          event.end ? "" : "point",
          outside ? "outside" : "",
          selected?.id === event.id ? "selected" : "",
          related.has(eventKey(event.id)) ? "related" : "",
        ].join(" ")}
        style={cardStyle(lane, at, bar)}
        {...keyOpen(T.nameId(event.name, event.id), (e) => openEvent(event, e))}
        onClick={(e) => {
          e.stopPropagation();
          openEvent(event, e);
        }}
        onMouseEnter={() => setHoverKey(eventKey(event.id))}
        onMouseMove={(e) => show(e, eventTip(event))}
        onMouseLeave={() => {
          hide();
          setHoverKey(null);
        }}
      >
        <span className="timeline-text" style={textStyle(bar, EVENT_LABEL_MAX)}>
          {startDate(dates.start)}
          <span className="overview-id">ev{event.id}</span>
          {event.name}
        </span>
        {endDate(dates)}
      </div>
      );
    };

    /**
     * 足すプロットの仮の札。枠の始まり・終わりの所に、押した行に置く。掴んで横に動かすと時刻、左端・右端を掴むと期間が変わり、枠の時刻にも入る。
     * 枠で時刻を直せば仮の札も動く
     */
    const renderDraft = () => {
      if (!plotEdit || plotEdit.id !== null || !scale) return null;
      const base = { start: plotEdit.form.start, end: plotEdit.form.end };
      const range = (draftDrag && shiftedRange(draftDrag.range, draftDrag.mode, draftDrag.dx)) || base;
      const start = dayOf(range.start, calendar);
      if (start === null) return null;
      const at = scale.toX(start);
      const bar = barOf(scale, start, dayOf(range.end, calendar));
      const name = plotEdit.form.name.trim();
      return (
        <div
          className={[
            "timeline-item",
            "overview-plot",
            "overview-draft",
            range.end ? "" : "point",
            labelOutside(bar, labelLength("", name || T.overview.newPlot, PLOT_LABEL_MAX)) ? "outside" : "",
            draftDrag ? "dragging" : "",
          ].join(" ")}
          style={cardStyle(draftLane, at, bar)}
          title={T.overview.draftHint}
          onPointerDown={onDraftDown}
          onPointerMove={(e) => draftDrag && setDraftDrag({ ...draftDrag, dx: e.clientX - draftDrag.startX })}
          onPointerUp={onDraftUp}
          onPointerCancel={() => setDraftDrag(null)}
          onClick={(e) => e.stopPropagation()}
        >
          {edges}
          <span className="timeline-text" style={textStyle(bar, PLOT_LABEL_MAX)}>
            {name || T.overview.newPlot}
            {draftDrag && target(range)}
          </span>
        </div>
      );
    };

    return (
      <div className="timeline-track overview-tree" style={{ width, height }} onClick={onPlotTrackClick}>
        {/* プロットどうしの線を押すと、親子を外すボタンを出す。細い線でも押せるよう、透明の太い線を重ねる。話・出来事への線は引くだけ */}
        <svg className={`overview-links ${lit ? "has-lit" : ""}`} width={width} height={height} aria-hidden="true">
          {links.map((one) =>
            isPlotKey(one.parent) && isPlotKey(one.child) ? (
              <g
                key={one.key}
                className={[
                  one.other ? "other" : "",
                  isLit(one) ? "lit" : "",
                  link?.parent === plotIdOf(one.parent) && link.child === plotIdOf(one.child) ? "picked" : "",
                ].join(" ")}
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
              <path key={one.key} className={`overview-link fixed ${isLit(one) ? "lit" : ""}`} d={one.d} />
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
        {placed.map(({ item: node, at, bar, lane }) =>
          node.kind === "plot" ? renderPlot(node.item, at, bar, lane) : renderEvent(node.item, at, bar, lane),
        )}
        {renderDraft()}
      </div>
    );
  };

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
            ? [storyLabel(plot.story_id)]
            : [
                data?.story_name ?? "",
                ...(edit.link
                  ? [(edit.link.as === "child" ? T.overview.childOf : T.overview.parentOf)(plotName(edit.link.plot))]
                  : []),
              ]
        }
        storyId={plot?.story_id ?? storyId}
        error={plotError}
        saving={savingPlot}
        canSave={canSavePlot}
        onChange={(form) => setPlotEdit((p) => (p ? { ...p, form } : p))}
        onSave={() => void savePlot()}
        onDelete={() => edit.id !== null && void removePlot(edit.id)}
        onClose={closePlot}
        onOpenPage={(e) => leaveTo(`/tables/plot/${edit.id}`, e)}
        onEpisode={(e) => edit.id !== null && goToEpisode(edit.id, e)}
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
              shareChapter(value);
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
        {data && <span className="hint">{T.overview.counts(plots.length, events.length)}</span>}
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
          <div className="overview-main">
            <div className={`timeline overview ${wiring ? "wiring" : ""}`}>
              <div className="timeline-scroll" ref={scrollBoxRef} onScroll={onScroll}>
                <div className="timeline-body" style={{ width: scale?.width }}>
                  <TimelineAxis
                    scale={scale}
                    ticks={ticks}
                    calendar={calendar}
                    gapTitle={T.overview.gap}
                    showTip={show}
                    hideTip={hide}
                  />
                  <div className="timeline-field">
                    <TimelineLines scale={scale} ticks={ticks} />
                    {renderTree()}
                  </div>
                </div>
              </div>
            </div>
            <EpisodeChart
              episodes={chartEpisodes}
              characterName={characterName}
              activePlotId={hoverKey?.startsWith("pl") ? Number(hoverKey.slice(2)) : (plotEdit?.id ?? null)}
              onHover={(id) => setHoverKey(id === null ? null : plotKey(id))}
              onOpen={openFromChart}
              showTip={show}
              hideTip={hide}
            />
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
      {/* 丸点から引いている線。札の欄のスクロールに切られないよう、画面の座標で全体に重ねて描く */}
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
      {plotTip?.ready && plotById.has(plotTip.id) && (
        <HoverCard x={plotTip.x} y={plotTip.y}>
          {renderPlotCard(plotById.get(plotTip.id)!)}
        </HoverCard>
      )}
    </div>
  );
  // 時刻の欄(左の枠・プロットを足すモーダル)も、軸と同じ暦で数える
  return <CalendarProvider calendar={calendar}>{content}</CalendarProvider>;
}
