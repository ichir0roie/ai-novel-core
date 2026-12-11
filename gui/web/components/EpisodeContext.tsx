"use client";

import { useState } from "react";
import ListTable from "@/components/ListTable";
import Modal from "@/components/Modal";
import type { Labels, Rec } from "@/lib/api";
import { tableMeta } from "@/lib/meta";
import { useOpenPage } from "@/lib/openPage";
import { T } from "@/lib/text";

type ContextTableKey = "event" | "story";
type ContextBlock = { items: Rec[]; labels: Labels };
type Context = Partial<Record<ContextTableKey, ContextBlock>>;

const CATEGORY_KEYS: ContextTableKey[] = ["event", "story"];

/** 話の時期・場所に重なる出来事・作品(`related.context`、閲覧専用)。種類ごとのボタンを横に並べ、
 * 押すとその一覧をモーダルの表で見る。 */
export default function EpisodeContext({ context }: { context: Context }) {
  const [open, setOpen] = useState<ContextTableKey | null>(null);
  const openPage = useOpenPage();

  const entries = CATEGORY_KEYS.filter((key) => (context[key]?.items.length ?? 0) > 0);
  if (entries.length === 0) return null;

  const active = open ? context[open] : null;
  const meta = open ? tableMeta(open) : null;

  return (
    <div className="panel related context-bar">
      <span className="context-title">{T.episodeContext.title}</span>
      {entries.map((key) => (
        <button key={key} type="button" onClick={() => setOpen(key)}>
          {key} ({context[key]!.items.length})
        </button>
      ))}
      {open && active && (
        <Modal title={`${open} (${active.items.length})`} onClose={() => setOpen(null)} wide>
          {meta ? (
            <ListTable meta={meta} data={active} onOpen={(id, e) => openPage(`/tables/${open}/${id}`, e)} />
          ) : (
            <div className="status info">{T.loading}</div>
          )}
        </Modal>
      )}
    </div>
  );
}
