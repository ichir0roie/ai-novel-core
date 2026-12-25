"use client";

import { useState, type MouseEvent } from "react";
import HoverCard from "@/components/HoverCard";

export type Tip = { x: number; y: number; lines: string[] } | null;

/** 図の上でマウスに追いかける吹き出し。`show(e, lines)` を onMouseMove に、`hide` を onMouseLeave に渡す。 */
export function useTooltip() {
  const [tip, setTip] = useState<Tip>(null);
  const show = (e: MouseEvent, lines: (string | null | undefined | false)[]) =>
    setTip({ x: e.clientX, y: e.clientY, lines: lines.filter((l): l is string => Boolean(l)) });
  const hide = () => setTip(null);
  return { tip, show, hide };
}

export default function Tooltip({ tip }: { tip: Tip }) {
  if (!tip) return null;
  return (
    <HoverCard x={tip.x} y={tip.y} className="tip">
      {tip.lines.join("\n")}
    </HoverCard>
  );
}
