import { useEffect } from "react";
import { selectedStoryId } from "@/lib/selectedStory";

// Menu の作品(`selectedStory`)は暦と API のヘッダに効き、選び直すとページを読み直すので、画面を絞る章は別に覚える
const STORAGE_KEY = "recent-chapter";
// 絞らないことを選ぶ前に選んでいた章。章を選ばないと何も出ない画面(Overview・Groups)が使う
const LAST_KEY = "last-chapter";
// 章で絞らないことを選んだ印。まだ何も選んでいない(キーが無い)ときと分ける
const ALL = "all";

// 章をまたいで全体を見る表。共有する章で絞らずに開き、ここで選んだ章もほかの画面へ渡さない
const WHOLE_TABLES = new Set(["story", "idea", "location"]);

/** 表の一覧が、章を全部の画面で共有するか */
export const sharesChapter = (table: string) => !WHOLE_TABLES.has(table);

/** 章フィルターの既定。画面で共有する、最後に選んだ章。null は絞らない。まだ何も選んでいなければ Menu の作品。
 * required(章を選ばないと何も出ない画面)なら、絞らないことを選んであっても、その前に選んだ章を返す */
export function defaultChapter(required = false): number | null {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === ALL && !required) return null;
    const id = Number(saved === ALL ? localStorage.getItem(LAST_KEY) : saved);
    if (Number.isInteger(id) && id > 0) return id;
  } catch {
    // 覚えられないブラウザでは、いつも Menu の作品から開く
  }
  return selectedStoryId();
}

/** 選んだ章を、画面で共有する既定として覚える */
export function shareChapter(id: number | null) {
  try {
    const before = localStorage.getItem(STORAGE_KEY);
    if (id === null && before !== null && before !== ALL) localStorage.setItem(LAST_KEY, before);
    localStorage.setItem(STORAGE_KEY, id === null ? ALL : String(id));
  } catch {
    // 覚えられないブラウザでは、次も Menu の作品から開く
  }
}

/** 章を付けずに開いたら既定の章を open で開き、章を付けて開いたらその章を既定にする。
 * enabled が false の画面(一人の人物・一つの場所を開いたときなど)では、既定を使わない。required は defaultChapter と同じ */
export function useDefaultChapter(
  chapterId: number | null,
  open: (chapterId: number) => void,
  { enabled = true, required = false }: { enabled?: boolean; required?: boolean } = {},
) {
  useEffect(() => {
    if (chapterId !== null) {
      // 既定で開いた章は覚え直さない(絞らないことを選んであるのに、Overview を開いただけで一覧の絞りが戻る)
      if (chapterId !== defaultChapter(required)) shareChapter(chapterId);
      return;
    }
    const chapter = enabled ? defaultChapter(required) : null;
    if (chapter !== null) open(chapter);
  }, [chapterId, open, enabled, required]);
}
