"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { listAllRecords, updateStories, type Rec } from "@/lib/api";
import NameId from "./NameId";
import MoveTree from "./MoveTree";
import { buildStoryTree, type StoryNode } from "@/lib/storyTree";
import { findNode } from "@/lib/tree";
import { inNewTab, useOpenPage } from "@/lib/openPage";
import { trackSaving, useSaveShortcut } from "@/lib/saving";
import { T } from "@/lib/text";
import { useRefresh } from "@/lib/refresh";

type Source = { stories: Rec[]; episodes: Rec[] };
// 編集モードで溜めている作品ごとの変更。適用するまで db に書かない
type Patch = { parent_story_id?: number | null; display_order?: number };
type Draft = Map<number, Patch>;

// 兄弟の並びどおりに display_order を上から 1, 2, … に振り直す
const renumber = (draft: Draft, ids: number[]): Draft => {
  const next = new Map(draft);
  ids.forEach((id, i) => next.set(id, { ...next.get(id), display_order: i + 1 }));
  return next;
};

/** 作品・話の一覧をそのまま引いて、作品の親子(`parent_story_id`)の木をブラウザで組む。タブに戻ったときに引き直す。
 *  上の Move ボタンで編集モードに入ると、行に Change parent と ▲▼ が出る。
 *  親の付け替え(MoveTree)は、新しい親の子の一番下に付く。
 *  兄弟の中の並びは ▲▼ で入れ替え、兄弟みんなの `display_order` を上から 1, 2, … に振り直す。
 *  変更はブラウザに溜め、Apply で一件ずつの `story.update_story.UpdateStory` をバッチ(`batch.run_batch.RunBatch`)にまとめて渡す。
 *  行の右クリックで、子の作品を足すメニューを出す。 */
export default function StoryTree({ chapterId }: { chapterId: number | null }) {
  const openPage = useOpenPage();
  const [source, setSource] = useState<Source | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [movingId, setMovingId] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Draft>(new Map());
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      const [stories, episodes] = await Promise.all([
        listAllRecords("story", { sort: "id", order: "asc" }),
        listAllRecords("episode", { sort: "id", order: "asc" }),
      ]);
      setSource({ stories, episodes });
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);
  useRefresh(load);

  const stories = useMemo(
    () => source?.stories.map((story) => ({ ...story, ...draft.get(Number(story.id)) })) ?? null,
    [source, draft],
  );
  // 溜めた変更のうち、db の値と違うもの。▲▼ を押して戻したものは出さない
  const changes = useMemo(
    () =>
      (source?.stories ?? []).flatMap((story) => {
        const patch = draft.get(Number(story.id)) ?? {};
        const changed = Object.entries(patch).filter(([key, value]) => (story[key] ?? null) !== value);
        return changed.length > 0 ? [{ id: Number(story.id), ...Object.fromEntries(changed) }] : [];
      }),
    [source, draft],
  );
  const nodes = useMemo(
    () => (source && stories ? buildStoryTree(stories, source.episodes) : null),
    [source, stories],
  );
  // 章で絞っても、並べ替え・親の付け替えは全部の作品(nodes)で数える。見せる枝だけを絞る
  const shown = useMemo(() => {
    if (nodes === null || chapterId === null) return nodes;
    const chapter = findNode(nodes, chapterId);
    return chapter ? [chapter] : [];
  }, [nodes, chapterId]);

  useEffect(() => {
    if (changes.length === 0) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [changes.length]);

  const moveTo = (id: number, parentId: number | null) => {
    setMovingId(null);
    if (nodes === null) return;
    const siblings = parentId === null ? nodes : (findNode(nodes, parentId)?.children ?? []);
    if (siblings.some((n) => n.id === id)) return;
    const next = renumber(draft, [...siblings.map((n) => n.id), id]);
    next.set(id, { ...next.get(id), parent_story_id: parentId });
    setDraft(next);
  };

  const shift = (siblings: StoryNode[], index: number, delta: -1 | 1) => {
    const ids = siblings.map((n) => n.id);
    [ids[index], ids[index + delta]] = [ids[index + delta], ids[index]];
    setDraft(renumber(draft, ids));
  };

  const leaveEditing = () => {
    setDraft(new Map());
    setMovingId(null);
    setEditing(false);
  };

  const apply = async () => {
    setSaveError(null);
    setSaving(true);
    try {
      await trackSaving(updateStories(changes).then(load));
      leaveEditing();
    } catch (e) {
      setSaveError(T.storyTree.applyFailed(e instanceof Error ? e.message : String(e)));
    } finally {
      setSaving(false);
    }
  };

  useSaveShortcut(() => void apply(), editing && changes.length > 0 && !saving);

  if (error) return <div className="status error">{error}</div>;
  if (!nodes || !shown) return <div className="status info">{T.loading}</div>;
  if (shown.length === 0) return <div className="status info">{T.storyTree.noStories}</div>;

  return (
    <div className="panel">
      <div className="toolbar">
        {editing ? (
          <>
            <button type="button" className="primary" disabled={changes.length === 0 || saving} onClick={() => void apply()}>
              {T.storyTree.apply(changes.length)}
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => {
                if (changes.length === 0 || window.confirm(T.storyTree.confirmDiscard(changes.length))) leaveEditing();
              }}
            >
              {T.storyTree.discard}
            </button>
            <span className="tree-move-hint">{T.storyTree.editHint}</span>
          </>
        ) : (
          <button type="button" onClick={() => setEditing(true)}>
            {T.storyTree.move}
          </button>
        )}
      </div>
      {saveError && <div className="status error">{saveError}</div>}
      <MoveTree
        name="story"
        nodes={shown}
        movable={editing}
        movingId={movingId}
        onMovingChange={setMovingId}
        onMove={moveTo}
        moveHint={T.storyTree.moveModeHint}
        moveToRoot={T.storyTree.moveToRoot}
        renderRow={(node) => (
          <>
            <Link
              href={`/tables/story/${node.id}`}
              className="tree-name"
              onClick={(e) => {
                // 編集モードで画面を移ると溜めた変更が消えるので、開かない(別タブなら消えない)
                if (editing && !inNewTab(e)) e.preventDefault();
              }}
            >
              <NameId name={node.name} id={node.id} />
            </Link>
            <span className="tree-meta">
              <span>{T.storyTree.episodes(node.episodes)}</span>
              {node.children.length > 0 && <span>{T.storyTree.stories(node.children.length)}</span>}
            </span>
            {!editing && (
              <Link href={`/overview?story_id=${node.id}`} className="tree-jump" title={T.storyTree.overviewTitle}>
                {T.storyTree.overview}
              </Link>
            )}
          </>
        )}
        renderActions={(node, siblings, index) =>
          editing &&
          ([-1, 1] as const).map((delta) => (
            <button
              key={delta}
              type="button"
              className="tree-move-btn"
              title={delta < 0 ? T.storyTree.moveUp : T.storyTree.moveDown}
              disabled={movingId !== null || !siblings[index + delta]}
              onClick={() => shift(siblings, index, delta)}
            >
              {delta < 0 ? "▲" : "▼"}
            </button>
          ))
        }
        menuItems={(node) => [
          { label: T.storyTree.addChild, onSelect: (e) => openPage(`/tables/story/new?parent_story_id=${node.id}`, e) },
        ]}
      />
    </div>
  );
}
