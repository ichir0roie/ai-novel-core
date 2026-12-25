"use client";

import { useLayoutEffect, useRef, useState, type ReactNode } from "react";

// マウスからずらす量(px)と、画面の縁から空ける量(px)
const OFFSET = 14;
const EDGE = 8;

/**
 * マウスの右下に出すカード。画面の右・下からはみ出すなら、マウスの左・上へ回す。
 * x・y はマウスの画面の座標(clientX・clientY)。マウスに追いかけさせるなら、onMouseMove で座標を渡し直す
 */
export default function HoverCard({ x, y, className = "hover-card", children }: { x: number; y: number; className?: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);
  // 中身が替わって大きさが変わったら測り直す(ResizeObserver は描く前に知らせる)
  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const measure = () => setSize({ width: element.offsetWidth, height: element.offsetHeight });
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  const place = (at: number, length: number, limit: number) => {
    if (at + OFFSET + length + EDGE <= limit) return at + OFFSET;
    return Math.max(EDGE, Math.min(at - OFFSET - length, limit - length - EDGE));
  };
  const left = size ? place(x, size.width, window.innerWidth) : x + OFFSET;
  const top = size ? place(y, size.height, window.innerHeight) : y + OFFSET;
  return (
    <div ref={ref} className={className} role="tooltip" style={{ left, top, visibility: size ? "visible" : "hidden" }}>
      {children}
    </div>
  );
}
