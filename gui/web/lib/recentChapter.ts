import { useEffect, useRef } from "react";
import { selectedStoryId } from "@/lib/selectedStory";

// Menu の作品(`selectedStory`)は暦と API のヘッダに効き、選び直すとページを読み直すので、章を選ぶ画面の直近の選択は別に覚える
const STORAGE_KEY = "recent-chapter";

function recentChapterId(): number | null {
  try {
    const id = Number(localStorage.getItem(STORAGE_KEY));
    return Number.isInteger(id) && id > 0 ? id : null;
  } catch {
    return null;
  }
}

function rememberChapter(id: number) {
  try {
    localStorage.setItem(STORAGE_KEY, String(id));
  } catch {
    // 覚えられないブラウザでは、次も Menu の作品から開く
  }
}

/** 章を選ぶ画面(オーバービュー・組織など)で共有する、直近に開いた章。
 * 章を付けずに開いたら、直近の章(無ければ Menu の作品)を開く。開いたあとに章を外したときは戻さない */
export function useRecentChapter(storyId: number | null, open: (storyId: number) => void) {
  const openedBare = useRef(false);
  useEffect(() => {
    if (openedBare.current) return;
    openedBare.current = true;
    const recent = recentChapterId() ?? selectedStoryId();
    if (storyId === null && recent !== null) open(recent);
  }, [storyId, open]);

  useEffect(() => {
    if (storyId !== null) rememberChapter(storyId);
  }, [storyId]);
}
