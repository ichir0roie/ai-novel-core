import { useEffect } from "react";
import { selectedStoryId } from "@/lib/selectedStory";

// Menu の作品(`selectedStory`)は暦と API のヘッダに効き、選び直すとページを読み直すので、画面を絞る章は別に覚える
const STORAGE_KEY = "recent-chapter";
// 章で絞らないことを選んだ印。まだ何も選んでいない(キーが無い)ときと分ける
const ALL = "all";

/** 章フィルターの既定。全部の画面で共有する、最後に選んだ章。null は絞らない。まだ何も選んでいなければ Menu の作品 */
export function defaultChapter(): number | null {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === ALL) return null;
    const id = Number(saved);
    if (Number.isInteger(id) && id > 0) return id;
  } catch {
    // 覚えられないブラウザでは、いつも Menu の作品から開く
  }
  return selectedStoryId();
}

/** 選んだ章を、全部の画面の既定として覚える */
export function shareChapter(id: number | null) {
  try {
    localStorage.setItem(STORAGE_KEY, id === null ? ALL : String(id));
  } catch {
    // 覚えられないブラウザでは、次も Menu の作品から開く
  }
}

/** 章を付けずに開いたら既定の章を open で開き、章を付けて開いたらその章を既定にする。
 * enabled が false の画面(一人の人物・一つの場所を開いたときなど)では、既定を使わない */
export function useDefaultChapter(chapterId: number | null, open: (chapterId: number) => void, enabled = true) {
  useEffect(() => {
    if (chapterId !== null) {
      shareChapter(chapterId);
      return;
    }
    const chapter = enabled ? defaultChapter() : null;
    if (chapter !== null) open(chapter);
  }, [chapterId, open, enabled]);
}
