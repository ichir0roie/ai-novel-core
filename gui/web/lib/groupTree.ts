import type { ChapterCharacter, ChapterGroup, ChapterGroups } from "@/lib/api";

/** 札に並べる成員の一人 */
export type Member = { character: ChapterCharacter; role: string | null; rank: number | null; memberId: number };

/** 章のプロットに登場人物か名前だけで出るか。出ない成員は札に薄く出す */
export const inChapter = (c: ChapterCharacter) => c.appears || c.mentioned;

/** 木の一つの節。`children` は札の真下に並べる子の群れ */
export type GroupNode = { group: ChapterGroup; children: GroupNode[] };

/** 群れを木に組む。上の群れが複数あれば、一番上の群れから最も遠い親の下に置き(子は親より下の段に来る)、
 * ほかの親からは線だけを引く。並びは id の順 */
export function buildForest(groups: ChapterGroup[]): GroupNode[] {
  const byId = new Map(groups.map((g) => [g.group_id, g]));
  const depth = new Map<number, number>();
  const depthOf = (g: ChapterGroup, seen: Set<number>): number => {
    const known = depth.get(g.group_id);
    if (known !== undefined) return known;
    // 輪は入口で止めているが、念のため同じ群れを二度たどらない
    seen.add(g.group_id);
    const parents = g.parents.map((p) => byId.get(p.parent_group_id)).filter((p): p is ChapterGroup => !!p && !seen.has(p.group_id));
    const value = parents.length === 0 ? 0 : Math.max(...parents.map((p) => depthOf(p, seen))) + 1;
    depth.set(g.group_id, value);
    return value;
  };
  groups.forEach((g) => depthOf(g, new Set()));

  const nodes = new Map(groups.map((g) => [g.group_id, { group: g, children: [] } as GroupNode]));
  const roots: GroupNode[] = [];
  for (const g of [...groups].sort((a, b) => a.group_id - b.group_id)) {
    const parents = g.parents.map((p) => byId.get(p.parent_group_id)).filter((p): p is ChapterGroup => !!p && depth.get(p.group_id)! < depth.get(g.group_id)!);
    const home = parents.reduce<ChapterGroup | undefined>((best, p) => (!best || depth.get(p.group_id)! > depth.get(best.group_id)! ? p : best), undefined);
    (home ? nodes.get(home.group_id)!.children : roots).push(nodes.get(g.group_id)!);
  }
  return roots;
}

/** 木の下に置いた親(`buildForest` の置き場所)を、群れごとに引く。線を親の札から真下へ引くか、脇の親から引くかを分ける */
export function homeParents(forest: GroupNode[]): Map<number, number> {
  const home = new Map<number, number>();
  const walk = (n: GroupNode) => n.children.forEach((c) => (home.set(c.group.group_id, n.group.group_id), walk(c)));
  forest.forEach(walk);
  return home;
}

/** 群れごとの成員。序列(1 が頭)の順に並べ、序列の外の人は後ろに置く。同じ序列なら章に出る人を先に、id の順。
 * `castOnly` なら章に出ない人を外す */
export function membersByGroup(data: ChapterGroups, castOnly: boolean): Map<number, Member[]> {
  const byId = new Map(data.characters.map((c) => [c.id, c]));
  const result = new Map<number, Member[]>();
  for (const g of data.groups) {
    const members: Member[] = [];
    for (const m of g.members) {
      const character = byId.get(m.character_id);
      if (!character || (castOnly && !inChapter(character))) continue;
      members.push({ character, role: m.role ?? null, rank: m.rank ?? null, memberId: m.member_id });
    }
    members.sort(
      (a, b) =>
        (a.rank ?? Infinity) - (b.rank ?? Infinity) ||
        Number(inChapter(b.character)) - Number(inChapter(a.character)) ||
        a.character.id - b.character.id,
    );
    result.set(g.group_id, members);
  }
  return result;
}
