import type { Options } from "react-markdown";
import remarkGfm from "remark-gfm";

/** mdast のうち、ここで触る形だけ。 */
type MdNode = { type: string; value?: string; children?: MdNode[]; data?: Record<string, unknown> };

/** 覚え書き・TODO の行の印(スキル episode の draft.md の「`@` の指示」)。全角も同じに読む */
const AUTHOR_NOTE = /^[@＠]/;

/** 段落の子を、改行で行ごとに分ける。 */
function splitLines(children: MdNode[]): MdNode[][] {
  const lines: MdNode[][] = [[]];
  for (const child of children) {
    if (child.type !== "text" || !child.value?.includes("\n")) {
      lines[lines.length - 1].push(child);
      continue;
    }
    child.value.split("\n").forEach((part, i) => {
      if (i > 0) lines.push([]);
      if (part !== "") lines[lines.length - 1].push({ type: "text", value: part });
    });
  }
  return lines;
}

function rewrite(node: MdNode): void {
  if (node.type === "paragraph" && node.children) {
    const out: MdNode[] = [];
    splitLines(node.children).forEach((line, i) => {
      if (i > 0) out.push({ type: "break" });
      const first = line[0];
      if (first?.type === "text" && AUTHOR_NOTE.test(first.value ?? "")) {
        out.push({ type: "authorNote", children: line, data: { hName: "span", hProperties: { className: ["author-note"] } } });
      } else {
        out.push(...line);
      }
    });
    node.children = out;
    return;
  }
  node.children?.forEach(rewrite);
}

/** 書いたとおりに改行し(マークダウンは一つの改行を空白として段落につなげるが、プロット・説明は行で書く)、
 * `@` で始まる行を覚え書きとして色を変えて出す remark のプラグイン。 */
function remarkLines() {
  return (tree: MdNode) => rewrite(tree);
}

/** 画面のマークダウンのプレビューで使うプラグイン。 */
export const markdownPlugins: Options["remarkPlugins"] = [remarkGfm, remarkLines];
