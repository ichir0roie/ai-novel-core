"use client";

import { useEffect, useMemo, useState, type MouseEvent, type ReactNode } from "react";
import { collapsibleIds, descendantIds, findNode, type TreeItem } from "@/lib/tree";
import { T } from "@/lib/text";
import { useTreeOpen } from "@/lib/treeOpen";

/** 行の右クリックで出すメニューの一項目 */
export type MenuItem = { label: string; danger?: boolean; onSelect: (e: MouseEvent) => void };

type Props<N extends TreeItem<N>> = {
  /** 開閉を覚える localStorage のキーの名前 */
  name: string;
  nodes: N[];
  /** 親の付け替えのボタンを出すか(作品の木は編集モードの間だけ) */
  movable: boolean;
  /** 付け替えている行(movingId)を、クリックした行(null は根)の子にする */
  onMove: (id: number, parentId: number | null) => void;
  /** 付け替えの案内(付け替えている行の名前を受ける)と、根にする欄の文 */
  moveHint: (name: string) => string;
  moveToRoot: string;
  /** 親の右へ子を連ねる横長の形(アイデアの組織図)。既定は縦に字下げする形 */
  horizontal?: boolean;
  /** 行の中身(名前・件数・リンク) */
  renderRow: (node: N) => ReactNode;
  /** 付け替えのボタンの右に出すボタン(兄弟の中の並べ替えなど) */
  renderActions?: (node: N, siblings: N[], index: number) => ReactNode;
  menuItems?: (node: N) => MenuItem[];
  /** 移動モードの出入りを親へ知らせる(編集モードの溜めた変更と合わせるため) */
  movingId: number | null;
  onMovingChange: (id: number | null) => void;
};

/** 親子の行を木で並べ、行の「Change parent」で移動モードに入って別の行をクリックすると、その行を親にする
 *  (ドラッグ&ドロップはタッチで動かず、量が多いとスクロールで見切れるので持たない)。
 *  開閉は行の頭のキャレット、名前のリンクで行を開く。行の右クリックで menuItems のメニューを出す。Escape で移動モード・メニューを抜ける。 */
export default function MoveTree<N extends TreeItem<N>>(props: Props<N>) {
  const { name, nodes, movable, onMove, moveHint, moveToRoot, horizontal, renderRow, renderActions, menuItems, movingId, onMovingChange } = props;
  const openState = useTreeOpen(name);
  const [menu, setMenu] = useState<{ node: N; x: number; y: number } | null>(null);
  const blocked = useMemo(() => (movingId === null ? new Set<number>() : descendantIds(nodes, movingId)), [nodes, movingId]);
  const movingNode = useMemo(() => (movingId === null ? null : findNode(nodes, movingId)), [nodes, movingId]);

  useEffect(() => {
    if (!menu && movingId === null) return;
    const close = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setMenu(null);
      onMovingChange(null);
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [menu, movingId, onMovingChange]);

  const moveHere = (parentId: number | null) => {
    if (movingId === null || movingId === parentId) return;
    onMove(movingId, parentId);
  };

  const nodeView = (node: N, siblings: N[], index: number): ReactNode => {
    const inMoveMode = movingId !== null;
    const isSelf = movingId === node.id;
    const isBlocked = inMoveMode && (isSelf || blocked.has(node.id));
    const classes = ["tree-row"];
    if (isSelf) classes.push("moving");
    else if (isBlocked) classes.push("move-blocked");
    else if (inMoveMode) classes.push("move-target");
    const key = String(node.id);
    const open = openState.isOpen(key);
    const hasChildren = node.children.length > 0;
    return (
      <li key={node.id} className="tree-node">
        <div
          className={classes.join(" ")}
          // 移動モードの間は、行のクリックで開閉・リンクへの移動をせず、クリックした行を親にする
          onClickCapture={(e) => {
            if (!inMoveMode || (e.target as HTMLElement).closest(".tree-move-btn")) return;
            e.preventDefault();
            e.stopPropagation();
            if (!isBlocked) moveHere(node.id);
          }}
          onContextMenu={(e) => {
            if (!menuItems) return;
            e.preventDefault();
            if (!inMoveMode) setMenu({ node, x: e.clientX, y: e.clientY });
          }}
        >
          {hasChildren ? (
            <button
              type="button"
              className="tree-caret"
              aria-label={open ? T.tree.collapse : T.tree.expand}
              onClick={() => openState.setOpen(key, !open)}
            >
              {open ? "▼" : "▶"}
            </button>
          ) : (
            <span className="tree-caret-spacer" />
          )}
          {renderRow(node)}
          {movable && (
            <button
              type="button"
              className="tree-move-btn"
              disabled={inMoveMode && !isSelf}
              onClick={() => onMovingChange(isSelf ? null : node.id)}
            >
              {isSelf ? T.tree.cancelMove : T.tree.changeParent}
            </button>
          )}
          {renderActions?.(node, siblings, index)}
        </div>
        {hasChildren && open && <ul className="tree">{node.children.map((child, i) => nodeView(child, node.children, i))}</ul>}
      </li>
    );
  };

  return (
    <>
      {movingId !== null && <div className="tree-move-hint">{moveHint(T.nameId(movingNode?.name, movingId))}</div>}
      {movingId !== null && (
        <button type="button" className="tree-root-drop" onClick={() => moveHere(null)}>
          {moveToRoot}
        </button>
      )}
      <button type="button" className="tree-root-drop" onClick={() => openState.closeAll(collapsibleIds(nodes))}>
        {T.tree.collapseAll}
      </button>
      <ul className={`tree tree-root ${horizontal ? "tree-horizontal" : ""}`}>{nodes.map((node, i) => nodeView(node, nodes, i))}</ul>
      {menu && menuItems && (
        <>
          <div
            className="context-menu-backdrop"
            onClick={() => setMenu(null)}
            onContextMenu={(e) => {
              e.preventDefault();
              setMenu(null);
            }}
          />
          <div className="context-menu" style={{ left: menu.x, top: menu.y }}>
            {menuItems(menu.node).map((item) => (
              <button
                key={item.label}
                type="button"
                className={`context-menu-item ${item.danger ? "danger" : ""}`}
                onClick={(e) => {
                  setMenu(null);
                  item.onSelect(e);
                }}
              >
                {item.label}
              </button>
            ))}
          </div>
        </>
      )}
    </>
  );
}
