"use client";

import { useLayoutEffect, useMemo, useRef, useState } from "react";
import NameId from "@/components/NameId";
import type { ChapterGroup } from "@/lib/api";
import { homeParents, inChapter, type GroupNode, type Member } from "@/lib/groupTree";
import { T } from "@/lib/text";

/** 押した成員。同じ人物が幾つもの群れにいれば、その人の行はどれも選んだ印になり、押した行(`memberId`)を見える所に保つ */
export type Picked = { characterId: number; memberId: number };

type Arrow = { key: string; d: string; side: boolean; label: string | null; lx: number; ly: number };
/** 群れどうしの線(味方・中立・敵)。札と札を曲線で結び、上下の線(直角に折れる)と見分ける */
type TieLine = { key: string; d: string; stance: string; label: string; title: string; lx: number; ly: number };

// 向きの文字は db の値なので、色だけを分ける。知らない値は中立の色にする
const stanceClass = (stance: string) => (stance === "敵" ? "enemy" : stance === "味方" ? "ally" : "neutral");

type Props = {
  forest: GroupNode[];
  members: Map<number, Member[]>;
  picked: Picked | null;
  onPick: (picked: Picked | null) => void;
  // 横の欄に動きを出している群れ
  pickedGroupId: number | null;
  onPickGroup: (groupId: number | null) => void;
};

/** 群れの木。子の群れを親の札の真下にまとめ、親の札の下端から子の札の上端へ組織図の線(下・横・下)を引く。
 * 脇の親(木では別の親の下に置いた群れの、もう一つの親)からの線は点線にする。線の脇の文字は、下の群れの成員が上の群れで持つ役。
 * 群れどうしの線(味方・中立・敵)は、線の行の social_group_1 の札から social_group_2 の札へ、向きの色の曲線で結ぶ */
export default function GroupTree({ forest, members, picked, onPick, pickedGroupId, onPickGroup }: Props) {
  const treeRef = useRef<HTMLDivElement>(null);
  const cardRefs = useRef(new Map<number, HTMLElement>());
  const [arrows, setArrows] = useState<Arrow[]>([]);
  const [tieLines, setTieLines] = useState<TieLine[]>([]);
  const home = useMemo(() => homeParents(forest), [forest]);
  const all = useMemo(() => {
    const list: ChapterGroup[] = [];
    const walk = (n: GroupNode) => (list.push(n.group), n.children.forEach(walk));
    forest.forEach(walk);
    return list;
  }, [forest]);

  // 札の大きさ・位置が変わるたびに(横の欄の開け閉め・絞り込み)引き直す
  useLayoutEffect(() => {
    const tree = treeRef.current;
    if (!tree) return;
    const draw = () => {
      const base = tree.getBoundingClientRect();
      const box = (id: number) => {
        const r = cardRefs.current.get(id)?.getBoundingClientRect();
        return r && { left: r.left - base.left, right: r.right - base.left, top: r.top - base.top, bottom: r.bottom - base.top };
      };
      const next: Arrow[] = [];
      for (const g of all) {
        const child = box(g.group_id);
        if (!child) continue;
        const sides = g.parents.filter((p) => p.parent_group_id !== home.get(g.group_id));
        g.parents.forEach((p) => {
          const parent = box(p.parent_group_id);
          if (!parent) return;
          const side = p.parent_group_id !== home.get(g.group_id);
          // 真下の親は子の札の真ん中へ、脇の親は子の札の右寄りへ入れて、線が重ならないようにする
          const x2 = side ? child.left + ((child.right - child.left) * (sides.indexOf(p) + 2)) / (sides.length + 2) : (child.left + child.right) / 2;
          const x1 = (parent.left + parent.right) / 2;
          const y1 = parent.bottom;
          const y2 = child.top - 2;
          // 兄弟の群れは横の棒を同じ高さで共にする(子の札の上端が揃うので)。脇の親は棒の高さをずらす
          const mid = side ? y2 - 12 : y1 + (y2 - y1) / 2;
          next.push({
            key: `${p.parent_group_id}-${g.group_id}`,
            d: `M ${x1} ${y1} V ${mid} H ${x2} V ${y2}`,
            side,
            label: p.member_role ?? null,
            // 文字は線に重ねず、矢じりの右脇に置く(どの線の役かが分かるように)
            lx: x2 + 8,
            ly: y2 - 4,
          });
        });
      }
      setArrows(next);

      const center = (b: { left: number; right: number; top: number; bottom: number }) => ({ x: (b.left + b.right) / 2, y: (b.top + b.bottom) / 2 });
      // 相手の札の向きの辺の真ん中から出す(横に離れていれば左右の辺、縦に離れていれば上下の辺)
      const anchor = (b: { left: number; right: number; top: number; bottom: number }, dx: number, dy: number) =>
        Math.abs(dx) > Math.abs(dy)
          ? { x: dx > 0 ? b.right : b.left, y: (b.top + b.bottom) / 2 }
          : { x: (b.left + b.right) / 2, y: dy > 0 ? b.bottom : b.top };
      const names = new Map(all.map((g) => [g.group_id, g.name]));
      const lines: TieLine[] = [];
      for (const g of all) {
        const a = box(g.group_id);
        if (!a) continue;
        // 線の行は両端の群れに一度ずつ載るので、social_group_1 の側(own)からだけ引く
        for (const tie of g.ties.filter((x) => x.own)) {
          const b = box(tie.group_id);
          if (!b) continue;
          const ca = center(a);
          const cb = center(b);
          const p0 = anchor(a, cb.x - ca.x, cb.y - ca.y);
          const p2 = anchor(b, ca.x - cb.x, ca.y - cb.y);
          const dx = p2.x - p0.x;
          const dy = p2.y - p0.y;
          const len = Math.hypot(dx, dy) || 1;
          // 向かい合う二本(両向きに一本ずつある線)は、id の小さい側から引く線と逆の側へ膨らませて重ねない
          const bend = (g.group_id < tie.group_id ? 1 : -1) * Math.min(60, 18 + len * 0.12);
          const c = { x: (p0.x + p2.x) / 2 - (dy / len) * bend, y: (p0.y + p2.y) / 2 + (dx / len) * bend };
          lines.push({
            key: `tie-${tie.tie_id}`,
            d: `M ${p0.x} ${p0.y} Q ${c.x} ${c.y} ${p2.x} ${p2.y}`,
            stance: tie.stance,
            label: tie.relation.length > 14 ? `${tie.relation.slice(0, 13)}…` : tie.relation,
            title: `${names.get(g.group_id)} → ${names.get(tie.group_id)}: ${tie.stance} / ${tie.relation}`,
            // 二次曲線の真ん中(t=0.5)に間柄を置く
            lx: 0.25 * p0.x + 0.5 * c.x + 0.25 * p2.x,
            ly: 0.25 * p0.y + 0.5 * c.y + 0.25 * p2.y,
          });
        }
      }
      setTieLines(lines);
    };
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(tree);
    cardRefs.current.forEach((card) => observer.observe(card));
    return () => observer.disconnect();
  }, [all, home, members]);

  // 横の欄が木に重なっても、押した行を見える所に保つ(欄が画面いっぱいに重なる狭い画面では、木を動かさない)
  useLayoutEffect(() => {
    if (!picked || window.matchMedia("(max-width: 800px)").matches) return;
    treeRef.current?.querySelector(`[data-member-id="${picked.memberId}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [picked]);

  // 群れの欄を開いたら、その札を左の段の見える所に寄せる(欄に隠れないように)
  useLayoutEffect(() => {
    if (pickedGroupId === null || window.matchMedia("(max-width: 800px)").matches) return;
    cardRefs.current.get(pickedGroupId)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [pickedGroupId]);

  const person = (m: Member, i: number, list: Member[]) => {
    const c = m.character;
    // 序列が変わる所で区切り、段を見せる(序列の無い人の段は点線)
    const tier = i > 0 && list[i - 1].rank !== m.rank ? (m.rank === null ? "tier-break loose" : "tier-break") : "";
    const on = picked?.characterId === c.id;
    const present = inChapter(c);
    return (
      <li key={m.memberId} className={tier}>
        <button
          type="button"
          className={`group-member ${present ? "" : "absent"} ${on ? "selected" : ""} ${m.rank === 1 ? "head" : ""}`}
          data-member-id={m.memberId}
          aria-pressed={on}
          // 行を開くのは人物の欄の Open だけにする(一回目の押下で欄が開くので、ダブルクリックは欄を開けて閉じてしまう)
          onClick={() => onPick(on ? null : { characterId: c.id, memberId: m.memberId })}
          // 札の幅に収まらない役・名前は省くので、全体を添える。章に出ないことも読み上げに入れる
          aria-label={[m.role ?? T.groups.noRole, T.nameId(c.name, c.id), !present && T.groups.notInChapter].filter(Boolean).join(" ")}
          title={[`${m.role ?? T.groups.noRole} ${T.nameId(c.name, c.id)}`, !present && T.groups.notInChapter].filter(Boolean).join("\n")}
        >
          <span className="group-role">{m.role ?? T.groups.noRole}</span>
          <span className="group-name">
            <NameId name={c.name} id={c.id} />
            {c.kind !== "人物" && <span className="hint"> ({c.kind})</span>}
            {c.mentioned && <span className="hint"> · {T.groups.mentioned}</span>}
          </span>
        </button>
      </li>
    );
  };

  const card = (g: ChapterGroup) => {
    const shown = members.get(g.group_id) ?? [];
    const on = pickedGroupId === g.group_id;
    return (
      <section
        key={g.group_id}
        className={`group-card ${g.related ? "related" : ""} ${on ? "selected" : ""}`}
        ref={(el) => {
          if (el) cardRefs.current.set(g.group_id, el);
          else cardRefs.current.delete(g.group_id);
        }}
      >
        <h2>
          {/* 行を開くのは群れの欄の Open だけにする(押すと欄が開くので、ダブルクリックは欄を開けて閉じてしまう) */}
          <button
            type="button"
            className="group-head"
            data-group-id={g.group_id}
            aria-pressed={on}
            title={T.groups.pickGroup(g.name)}
            onClick={() => onPickGroup(on ? null : g.group_id)}
          >
            <NameId name={g.name} id={g.group_id} />
          </button>{" "}
          <span className="group-kind">@{g.kind}</span>
          {g.related && <span className="group-kind" title={T.groups.relatedHint}> ({T.groups.related})</span>}
        </h2>
        {/* 関連の群れは成員がいなくても (related) で足りるので、空の行を出さない */}
        {shown.length === 0 ? !g.related && <p className="hint">{T.groups.noMembers}</p> : <ul>{shown.map(person)}</ul>}
      </section>
    );
  };

  const node = (n: GroupNode) => (
    <div key={n.group.group_id} className="group-node">
      {card(n.group)}
      {n.children.length > 0 && <div className="group-children">{n.children.map(node)}</div>}
    </div>
  );

  return (
    <div className="groups-scroll">
      <div className="groups-tree" ref={treeRef}>
        <svg className="groups-arrows" aria-hidden="true">
          <defs>
            <marker id="groups-arrowhead" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" />
            </marker>
            {["enemy", "ally", "neutral"].map((s) => (
              <marker key={s} id={`groups-tie-${s}`} className={`tie-head ${s}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto">
                <path d="M 0 0 L 10 5 L 0 10 z" />
              </marker>
            ))}
          </defs>
          {tieLines.map((l) => (
            <g key={l.key} className={`tie ${stanceClass(l.stance)}`}>
              <title>{l.title}</title>
              <path d={l.d} markerEnd={`url(#groups-tie-${stanceClass(l.stance)})`} />
              <text x={l.lx} y={l.ly} textAnchor="middle">
                {l.label}
              </text>
            </g>
          ))}
          {arrows.map((a) => (
            <g key={a.key}>
              <path d={a.d} className={a.side ? "side" : undefined} markerEnd="url(#groups-arrowhead)" />
              {a.label && (
                <text x={a.lx} y={a.ly}>
                  {a.label}
                </text>
              )}
            </g>
          ))}
        </svg>
        <div className="groups-forest">{forest.map(node)}</div>
      </div>
    </div>
  );
}
