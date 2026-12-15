import { createRecord, getRecord } from "@/lib/api";
import { inNewTab, openInNewTab, type OpenModifiers } from "@/lib/openPage";

/** プロットの話。created は、話が無かったのでいま作ったか */
export type PlotEpisode = { id: number; created: boolean };

const episodeIdOf = async (plotId: number) =>
  ((await getRecord("plot", plotId)).record.episode_id as number | null | undefined) ?? null;

/**
 * プロットの話の id。画面に読んである値は古いことがある(別のタブ・AI が作った)ので、db を読み直して、話があればそれを、無ければ作って返す。
 * 話とプロットは一対一(`episode.plot_id` は一意)なので、読んでから作るまでに別の所で作られて失敗したら、作られた話を返す
 */
export async function ensurePlotEpisode(plotId: number): Promise<PlotEpisode> {
  const existing = await episodeIdOf(plotId);
  if (existing !== null) return { id: existing, created: false };
  try {
    const created = await createRecord("episode", { plot_id: plotId });
    return { id: Number(created.record.id), created: true };
  } catch (e) {
    const raced = await episodeIdOf(plotId).catch(() => null);
    if (raced !== null) return { id: raced, created: false };
    throw e;
  }
}

/**
 * プロットの話のページへ移る(話が無ければ作ってから)。Ctrl(⌘)を押しながらなら別タブで開く。
 * 別タブは押した時に空のまま開いておく(db を待ってから開くと、ブラウザがポップアップとして止める)。しくじったら閉じる
 */
export async function openPlotEpisode(
  plotId: number,
  e: OpenModifiers | undefined,
  push: (href: string) => void,
): Promise<PlotEpisode> {
  const newTab = inNewTab(e);
  const tab = newTab ? window.open("", "_blank") : null;
  if (tab) tab.opener = null;
  try {
    const episode = await ensurePlotEpisode(plotId);
    const href = `/tables/episode/${episode.id}`;
    if (tab) tab.location.href = href;
    else if (newTab) openInNewTab(href);
    else push(href);
    return episode;
  } catch (err) {
    tab?.close();
    throw err;
  }
}
