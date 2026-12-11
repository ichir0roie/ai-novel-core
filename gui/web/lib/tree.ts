/** 親子の列(`parent_story_id`・`parent_idea_id` など)で組んだ木に共通の道具。 */

export type TreeItem<N> = { id: number; name: string | null; children: N[] };

export const num = (v: unknown): number | null => (typeof v === "number" ? v : null);
export const str = (v: unknown): string | null => (v == null ? null : String(v));

/** id のノードを木から探す。 */
export function findNode<N extends TreeItem<N>>(nodes: N[], id: number): N | null {
  for (const n of nodes) {
    if (n.id === id) return n;
    const found = findNode(n.children, id);
    if (found) return found;
  }
  return null;
}

/** id の子孫(自分自身は含まない)の id 集合。親の付け替えで、循環になる親の候補を弾くのに使う。 */
export function descendantIds<N extends TreeItem<N>>(nodes: N[], id: number): Set<number> {
  const result = new Set<number>();
  const collect = (n: N) => {
    for (const child of n.children) {
      result.add(child.id);
      collect(child);
    }
  };
  const target = findNode(nodes, id);
  if (target) collect(target);
  return result;
}

/** 子を持つ(開閉できる)ノードの id をすべて集める。「すべて閉じる」で使う。 */
export function collapsibleIds<N extends TreeItem<N>>(nodes: N[]): string[] {
  const result: string[] = [];
  const collect = (n: N) => {
    if (n.children.length > 0) {
      result.push(String(n.id));
      n.children.forEach(collect);
    }
  };
  nodes.forEach(collect);
  return result;
}
