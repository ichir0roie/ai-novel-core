/** 一覧で選んだ章と並びをブラウザの localStorage に覚え、引数の無い URL で開いたときの既定にする。
 * 検索の文字・ページは、開くたびに変わるので覚えない。 */

// 覚える表と、その表で覚える引数
const REMEMBERED: Partial<Record<string, readonly string[]>> = { plot: ["story_id", "sort", "order"] };

const storageKey = (table: string) => `list-defaults:${table}`;

export const remembersList = (table: string) => table in REMEMBERED;

/** 覚えてある引数。無ければ空 */
export function savedListParams(table: string): URLSearchParams {
  try {
    return new URLSearchParams(localStorage.getItem(storageKey(table)) ?? "");
  } catch {
    // 読めないブラウザでは、表の既定の並びで開く
    return new URLSearchParams();
  }
}

/** changed(変えた引数の名前)に覚える引数があれば、params の今の値を覚える */
export function rememberListParams(table: string, params: URLSearchParams, changed: string[]) {
  const keys = REMEMBERED[table];
  if (!keys || !changed.some((key) => keys.includes(key))) return;
  const kept = new URLSearchParams([...params].filter(([key]) => keys.includes(key)));
  try {
    localStorage.setItem(storageKey(table), kept.toString());
  } catch {
    // 覚えられないブラウザでは、次も表の既定の並びで開く
  }
}
