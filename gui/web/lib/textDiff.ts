/** 前の文と今の文を段落(行)で突き合わせた一かたまり。同じ所は before だけを持つ */
export type DiffBlock = { same: true; lines: string[] } | { same: false; before: string[]; after: string[] };
/** 変わった所の中の一続きの字。only は、片方にしか無いか */
export type DiffPart = { text: string; only: boolean };

// 字ごとの突き合わせは長さの積に比例して重いので、大きく書き直した所では行わない
const MAX_CELLS = 1_000_000;
// 似ていない文どうしを字で突き合わせると、助詞などの偶然の一致で細切れに塗られて読めない
const MIN_SIMILARITY = 0.5;

/** 一番長い共通の並びに入る、両方の位置の組 */
function commonPairs<E>(a: ArrayLike<E>, b: ArrayLike<E>): [number, number][] {
  const width = b.length + 1;
  const lengths = new Uint32Array((a.length + 1) * width);
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      const at = i * width + j;
      lengths[at] = a[i] === b[j] ? lengths[at + width + 1] + 1 : Math.max(lengths[at + width], lengths[at + 1]);
    }
  }
  const pairs: [number, number][] = [];
  for (let i = 0, j = 0; i < a.length && j < b.length; ) {
    if (a[i] === b[j]) pairs.push([i++, j++]);
    else if (lengths[(i + 1) * width + j] >= lengths[i * width + j + 1]) i++;
    else j++;
  }
  return pairs;
}

export function diffLines(before: string, after: string): DiffBlock[] {
  const a = before.split("\n");
  const b = after.split("\n");
  const blocks: DiffBlock[] = [];
  let i = 0;
  let j = 0;
  for (const [x, y] of [...commonPairs(a, b), [a.length, b.length] as const]) {
    if (x > i || y > j) blocks.push({ same: false, before: a.slice(i, x), after: b.slice(j, y) });
    if (x < a.length) {
      const last = blocks.at(-1);
      if (last?.same) last.lines.push(a[x]);
      else blocks.push({ same: true, lines: [a[x]] });
    }
    i = x + 1;
    j = y + 1;
  }
  return blocks;
}

const partsOf = (text: string, common: Set<number>): DiffPart[] => {
  const parts: DiffPart[] = [];
  for (let i = 0; i < text.length; i++) {
    const only = !common.has(i);
    const last = parts.at(-1);
    if (last && last.only === only) last.text += text[i];
    else parts.push({ text: text[i], only });
  }
  return parts;
};

/** 変わった所の前と今を字で突き合わせる。大きく違えば、どこも塗り分けない */
export function diffParts(before: string, after: string): [DiffPart[], DiffPart[]] {
  const plain = (text: string): DiffPart[] => (text === "" ? [] : [{ text, only: false }]);
  if (before === "" || after === "" || before.length * after.length > MAX_CELLS) return [plain(before), plain(after)];
  const pairs = commonPairs(before, after);
  if (pairs.length < Math.max(before.length, after.length) * MIN_SIMILARITY) return [plain(before), plain(after)];
  return [partsOf(before, new Set(pairs.map(([i]) => i))), partsOf(after, new Set(pairs.map(([, j]) => j)))];
}

/** `index` 番目の変わった所だけを前の文に戻した、今の文 */
export const restoreBlock = (blocks: DiffBlock[], index: number): string =>
  blocks.flatMap((block, i) => (block.same ? block.lines : i === index ? block.before : block.after)).join("\n");
