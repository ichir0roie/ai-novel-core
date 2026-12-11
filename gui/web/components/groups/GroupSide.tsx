"use client";

import { useEffect, useMemo, useRef, useState, type MouseEvent } from "react";
import NameId from "@/components/NameId";
import SideHead from "@/components/SideHead";
import { getGroupTimeline, type GroupTimeline } from "@/lib/api";
import { T } from "@/lib/text";

type Props = {
  groupId: number;
  onOpen: (link: string, e: MouseEvent) => void;
  onClose: () => void;
};

type Entry =
  | {
      key: string;
      kind: "history";
      start: string | null;
      history: GroupTimeline["histories"][number];
    }
  | {
      key: string;
      kind: "plot";
      start: string | null;
      plot: GroupTimeline["plots"][number];
    };

// 時刻は暦の表記(年/月/日 時:分:秒)で、桁を揃えて来るので文字のまま比べられる。日まで出せば足りる
const day = (stamp: string | null | undefined) =>
  stamp ? stamp.split(" ")[0] : null;
const byTime = (a: Entry, b: Entry) =>
  a.start === b.start
    ? 0
    : a.start === null
      ? 1
      : b.start === null
        ? -1
        : a.start < b.start
          ? -1
          : 1;

/** 押した群れの時期ごとの動き。来歴(成員が知って動くこと)と、群れを結んだプロット(作者の段取り)を一本の時間の線に並べ、
 * 点の塗りで見分ける。ルールは期間つきで下に並べる */
export default function GroupSide({ groupId, onOpen, onClose }: Props) {
  const [data, setData] = useState<GroupTimeline | null>(null);
  const [error, setError] = useState<string | null>(null);
  const asideRef = useRef<HTMLElement>(null);

  // 開いたら欄に移り、Escape で閉じる(閉じたあとの位置は、開いた札へ呼ぶ側が戻す)
  useEffect(() => {
    asideRef.current?.focus({ preventScroll: true });
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [groupId, onClose]);

  useEffect(() => {
    let alive = true;
    getGroupTimeline(groupId).then(
      (result) => alive && (setData(result), setError(null)),
      (e) => alive && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      alive = false;
    };
  }, [groupId]);

  const entries = useMemo<Entry[]>(
    () =>
      data
        ? [
            ...data.histories.map((h): Entry => ({
              key: `h${h.history_id}`,
              kind: "history",
              start: h.start ?? null,
              history: h,
            })),
            ...data.plots.map((p): Entry => ({
              key: `p${p.plot_id}`,
              kind: "plot",
              start: p.start ?? null,
              plot: p,
            })),
          ].sort(byTime)
        : [],
    [data],
  );

  const title = data ? (
    <>
      <NameId name={data.name} id={data.group_id} />{" "}
      <span className="group-kind">@{data.kind}</span>
    </>
  ) : (
    T.idMark(groupId)
  );

  return (
    <aside
      ref={asideRef}
      tabIndex={-1}
      className="viz-side groups-side"
      aria-label={data ? T.nameId(data.name, data.group_id) : T.idMark(groupId)}
    >
      <div className="groups-side-head">
        <SideHead
          title={title}
          onOpen={(e) =>
            onOpen(data?.link ?? `/tables/social_group/${groupId}`, e)
          }
          onClose={onClose}
        />
      </div>
      {error && <div className="status error">{error}</div>}
      {!data ? (
        !error && <div className="status info">{T.loading}</div>
      ) : (
        <>
          <h3 className="group-flow-title">{T.groups.flow}</h3>
          {entries.length === 0 ? (
            <p className="hint group-flow-empty">{T.groups.noFlow}</p>
          ) : (
            <>
              <ul className="group-flow-legend">
                <li>
                  <span className="group-flow-dot history" aria-hidden="true" />
                  {T.groups.legendHistory}
                </li>
                <li>
                  <span className="group-flow-dot plot" aria-hidden="true" />
                  {T.groups.legendPlot}
                </li>
              </ul>
              <ol className="group-flow">
                {entries.map((entry) => (
                  <li
                    key={entry.key}
                    className={`group-flow-item ${entry.kind}`}
                  >
                    <time className="group-flow-day">
                      {day(entry.start) ?? T.groups.noTime}
                    </time>
                    <span
                      className={`group-flow-dot ${entry.kind}`}
                      aria-hidden="true"
                    />
                    <div className="group-flow-body">
                      {entry.kind === "history" ? (
                        <>
                          <span className="visually-hidden">
                            {T.groups.history}:{" "}
                          </span>
                          <p className="group-flow-text">
                            {entry.history.description}
                          </p>
                          {/* 知る相手の無い行はだれも知らないので、添え書きを出さない */}
                          {entry.history.knowers.length > 0 && (
                            <p className="hint group-flow-meta">
                              {T.groups.knownBy(
                                entry.history.knowers.join("、"),
                              )}
                            </p>
                          )}
                        </>
                      ) : (
                        <>
                          <span className="visually-hidden">
                            {T.groups.plot}:{" "}
                          </span>
                          <button
                            type="button"
                            className="link group-flow-plot"
                            onClick={(e) => onOpen(entry.plot.link, e)}
                          >
                            <NameId
                              name={entry.plot.name}
                              id={entry.plot.plot_id}
                            />
                          </button>
                          {entry.plot.end && (
                            <p className="hint group-flow-meta">
                              {T.span(
                                day(entry.plot.start),
                                day(entry.plot.end),
                              )}
                            </p>
                          )}
                        </>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </>
          )}

          <h3 className="group-flow-title">{T.groups.rules}</h3>
          {data.norms.length === 0 ? (
            <p className="hint">{T.groups.noRules}</p>
          ) : (
            <table className="group-rules">
              <tbody>
                {data.norms.map((norm) => (
                  <tr
                    key={norm.norm_id}
                    className={norm.end ? "closed" : undefined}
                  >
                    <th scope="row">{norm.kind}</th>
                    <td>
                      {norm.text}
                      {(norm.start || norm.end) && (
                        <div className="hint">
                          {T.span(day(norm.start), day(norm.end))}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {data.plot && (
            <>
              <h3 className="group-flow-title">{T.groups.authorPlan}</h3>
              <p className="hint group-plan-hint">{T.groups.authorPlanHint}</p>
              <p className="group-plan">{data.plot}</p>
            </>
          )}
        </>
      )}
    </aside>
  );
}
