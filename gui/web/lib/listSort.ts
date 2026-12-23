/** 一覧の並びを、表ごとにブラウザの localStorage に覚え、引数の無い URL で開いたときの既定にする。 */

const storageKey = (table: string) => `list-sort:${table}`;

/** 覚えてある並び(`sort`・`order`)。無ければ空 */
export function savedSort(table: string): URLSearchParams {
  try {
    return new URLSearchParams(localStorage.getItem(storageKey(table)) ?? "");
  } catch {
    // 読めないブラウザでは、表の既定の並びで開く
    return new URLSearchParams();
  }
}

export function rememberSort(table: string, sort: { sort: string; order: string }) {
  try {
    localStorage.setItem(storageKey(table), new URLSearchParams(sort).toString());
  } catch {
    // 覚えられないブラウザでは、次も表の既定の並びで開く
  }
}
