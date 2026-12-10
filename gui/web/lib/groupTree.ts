import type { ChapterCharacter, ChapterGroup, ChapterGroups } from "@/lib/api";

/** 札に並べる成員の一人 */
export type Member = { character: ChapterCharacter; role: string | null; rank: number | null; memberId: number };

/** 章のプロットに登場人物か名前だけで出るか。出ない成員は札に薄く出す */
export const inChapter = (c: ChapterCharacter) => c.appears || c.mentioned;

/** 群れを層に分ける。層は一番上の群れからの最も長い道のりの段数で、上の群れが複数あっても一番下の段に置く。
 * 層の中は、上の群れの並びの平均の位置で並べ、矢印が交わりにくくする */
export function layerGroups(groups: ChapterGroup[]): ChapterGroup[][] {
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

  const layers: ChapterGroup[][] = [];
  groups.forEach((g) => (layers[depth.get(g.group_id)!] ??= []).push(g));
  const position = new Map<number, number>();
  return layers.map((layer) => {
    const center = (g: ChapterGroup) => {
      const placed = g.parents.map((p) => position.get(p.parent_group_id)).filter((x): x is number => x !== undefined);
      return placed.length === 0 ? Infinity : placed.reduce((a, b) => a + b, 0) / placed.length;
    };
    const sorted = [...layer].sort((a, b) => center(a) - center(b) || a.group_id - b.group_id);
    sorted.forEach((g, i) => position.set(g.group_id, (i + 0.5) / sorted.length));
    return sorted;
  });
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
