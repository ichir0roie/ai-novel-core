"use client";

import { useLayoutEffect, useRef, useState, type MouseEvent } from "react";
import NameId from "@/components/NameId";
import type { ChapterGroup } from "@/lib/api";
import { inChapter, type Member } from "@/lib/groupTree";
import { T } from "@/lib/text";

/** 押した成員。同じ人物が幾つもの群れにいれば、その人の行はどれも選んだ印になり、押した行(`memberId`)を見える所に保つ */
export type Picked = { characterId: number; memberId: number };

type Arrow = { key: string; d: string; label: string | null; lx: number; ly: number };

type Props = {
  layers: ChapterGroup[][];
  members: Map<number, Member[]>;
  picked: Picked | null;
  onPick: (picked: Picked | null) => void;
  onOpen: (link: string, e: MouseEvent) => void;
};

/** 群れの木。一番上の群れから下へ層ごとに札を並べ、上の群れの札の下端から下の群れの札の上端へ矢印を引く。
 * 矢印の脇の文字は、下の群れの成員が上の群れで持つ役 */
export default function GroupTree({ layers, members, picked, onPick, onOpen }: Props) {
  const treeRef = useRef<HTMLDivElement>(null);
  const cardRefs = useRef(new Map<number, HTMLElement>());
  const [arrows, setArrows] = useState<Arrow[]>([]);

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
      for (const g of layers.flat()) {
        const child = box(g.group_id);
        if (!child) continue;
        g.parents.forEach((p, i) => {
          const parent = box(p.parent_group_id);
          if (!parent) return;
          // 上の群れが複数あれば、子の札の上端で入る所をずらす
          const x2 = child.left + ((child.right - child.left) * (i + 1)) / (g.parents.length + 1);
          const x1 = (parent.left + parent.right) / 2;
          const y1 = parent.bottom;
          const y2 = child.top - 2;
          const mid = (y1 + y2) / 2;
          next.push({
            key: `${p.parent_group_id}-${g.group_id}`,
            d: `M ${x1} ${y1} C ${x1} ${mid}, ${x2} ${mid}, ${x2} ${y2}`,
            label: p.member_role ?? null,
            // 文字は線に重ねず、矢じりの右脇に置く(どの矢印の役かが分かるように)
            lx: x2 + 8,
            ly: y2 - 6,
          });
        });
      }
      setArrows(next);
    };
    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(tree);
    cardRefs.current.forEach((card) => observer.observe(card));
    return () => observer.disconnect();
  }, [layers, members]);

  // 横の欄が木に重なっても、押した行を見える所に保つ(欄が画面いっぱいに重なる狭い画面では、木を動かさない)
  useLayoutEffect(() => {
    if (!picked || window.matchMedia("(max-width: 800px)").matches) return;
    treeRef.current?.querySelector(`[data-member-id="${picked.memberId}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [picked]);

  const person = (m: Member) => {
    const c = m.character;
    const on = picked?.characterId === c.id;
    const present = inChapter(c);
    return (
      <li key={m.memberId}>
        <button
          type="button"
          className={`group-member ${present ? "" : "absent"} ${on ? "selected" : ""}`}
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
    return (
      <section
        key={g.group_id}
        className="group-card"
        ref={(el) => {
          if (el) cardRefs.current.set(g.group_id, el);
          else cardRefs.current.delete(g.group_id);
        }}
      >
        <h2 onDoubleClick={(e) => onOpen(g.link, e)}>
          <NameId name={g.name} id={g.group_id} /> <span className="group-kind">@{g.kind}</span>
        </h2>
        {shown.length === 0 ? <p className="hint">{T.groups.noMembers}</p> : <ul>{shown.map(person)}</ul>}
      </section>
    );
  };

  return (
    <div className="groups-scroll">
      <div className="groups-tree" ref={treeRef}>
        <svg className="groups-arrows" aria-hidden="true">
          <defs>
            <marker id="groups-arrowhead" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" />
            </marker>
          </defs>
          {arrows.map((a) => (
            <g key={a.key}>
              <path d={a.d} markerEnd="url(#groups-arrowhead)" />
              {a.label && (
                <text x={a.lx} y={a.ly}>
                  {a.label}
                </text>
              )}
            </g>
          ))}
        </svg>
        {layers.map((layer, i) => (
          <div key={i} className="groups-layer">
            {layer.map(card)}
          </div>
        ))}
      </div>
    </div>
  );
}
