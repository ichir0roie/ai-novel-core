import type { Rec } from "./api";
import { num, str } from "./tree";

/** アイデア一覧のツリー。`parent_idea_id` で木にする(場所と違い relationship は無いので、素の列だけで組む)。 */

export type IdeaNode = {
  id: number;
  name: string | null;
  children: IdeaNode[];
};

export function buildIdeaTree(ideas: Rec[]): IdeaNode[] {
  const known = new Set(ideas.map((i) => Number(i.id)));
  const childrenOf = new Map<number | null, Rec[]>();
  for (const idea of [...ideas].sort((a, b) => Number(a.id) - Number(b.id))) {
    const parent = num(idea.parent_idea_id);
    const key = parent !== null && known.has(parent) ? parent : null;
    childrenOf.set(key, [...(childrenOf.get(key) ?? []), idea]);
  }

  const node = (idea: Rec): IdeaNode => ({
    id: Number(idea.id),
    name: str(idea.name),
    children: (childrenOf.get(Number(idea.id)) ?? []).map(node),
  });
  return (childrenOf.get(null) ?? []).map(node);
}
