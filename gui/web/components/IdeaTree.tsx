"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { deleteIdeaDetachingChildren, listAllRecords, updateRecord, type Rec } from "@/lib/api";
import NameId from "./NameId";
import MoveTree from "./MoveTree";
import { buildIdeaTree, type IdeaNode } from "@/lib/ideaTree";
import { useOpenPage } from "@/lib/openPage";
import { T } from "@/lib/text";
import { useRefresh } from "@/lib/refresh";

/** アイデア一覧を、親の右へ子を連ねる組織図の形の木で出す。親の付け替えはその場で `parent_idea_id` を保存する。 */
export default function IdeaTree({ chapterId }: { chapterId: number | null }) {
  const openPage = useOpenPage();
  const [ideas, setIdeas] = useState<Rec[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [movingId, setMovingId] = useState<number | null>(null);

  const load = useCallback(async () => {
    try {
      const items = await listAllRecords("idea", {
        sort: "id",
        order: "asc",
        ...(chapterId === null ? {} : { chapter: String(chapterId) }),
      });
      setIdeas(items);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [chapterId]);

  useEffect(() => {
    void load();
  }, [load]);
  useRefresh(load);

  const nodes = useMemo(() => (ideas ? buildIdeaTree(ideas) : []), [ideas]);

  const moveTo = async (id: number, parentId: number | null) => {
    setSaveError(null);
    try {
      await updateRecord("idea", id, { parent_idea_id: parentId });
      await load();
      setMovingId(null);
    } catch (e) {
      setSaveError(T.ideaTree.moveFailed(e instanceof Error ? e.message : String(e)));
    }
  };

  const onDelete = async (node: IdeaNode) => {
    if (!window.confirm(T.record.confirmDeleteIdea(T.nameId(node.name, node.id), node.children.length))) return;
    setSaveError(null);
    try {
      await deleteIdeaDetachingChildren(node.id, node.children.map((child) => child.id));
      await load();
    } catch (e) {
      setSaveError(T.ideaTree.deleteFailed(e instanceof Error ? e.message : String(e)));
    }
  };

  if (error) return <div className="status error">{error}</div>;
  if (!ideas) return <div className="status info">{T.loading}</div>;
  if (nodes.length === 0) return <div className="status info">{T.ideaTree.empty}</div>;

  return (
    <div className="panel">
      {saveError && <div className="status error">{saveError}</div>}
      <MoveTree
        name="idea"
        nodes={nodes}
        horizontal
        movable
        movingId={movingId}
        onMovingChange={setMovingId}
        onMove={(id, parentId) => void moveTo(id, parentId)}
        moveHint={T.ideaTree.moveModeHint}
        moveToRoot={T.ideaTree.moveToRoot}
        renderRow={(node) => (
          <Link href={`/tables/idea/${node.id}`} className="tree-name">
            <NameId name={node.name} id={node.id} />
          </Link>
        )}
        menuItems={(node) => [
          { label: T.ideaTree.addChild, onSelect: (e) => openPage(`/tables/idea/new?parent_idea_id=${node.id}`, e) },
          { label: T.ideaTree.delete, danger: true, onSelect: () => void onDelete(node) },
        ]}
      />
    </div>
  );
}
