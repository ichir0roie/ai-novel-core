"use client";

import Link from "next/link";
import ReactMarkdown from "react-markdown";
import { markdownPlugins } from "@/lib/markdown";
import EpisodeCharacterRelations from "@/components/EpisodeCharacterRelations";
import NameId from "@/components/NameId";
import { useOptions } from "@/components/ReferenceSelect";
import type { Labels, Rec } from "@/lib/api";
import { useOpenPage } from "@/lib/openPage";
import { T } from "@/lib/text";

/** 選択肢から名前を引いて、名前と id を出す。選択肢に無ければ `fallback`、それも無ければ id だけ */
function OptionName({ table, id, fallback }: { table: string; id: unknown; fallback?: string }) {
  const options = useOptions(table);
  const label = options.find((o) => o.id === Number(id))?.label ?? fallback;
  return <NameId name={label} id={id} />;
}

const none = <span className="hint">—</span>;

type CardProps = {
  plot: Rec;
  /** カードの頭に添える、どのプロットか(「↑ Parent」など) */
  label: string;
  /** 作品を出すか(開いたプロットと違う作品のプロットだけに出す) */
  showStory: boolean;
  /** 歳と関係は、どのプロットでも開いたプロット・話の開始の時点で数える */
  at: unknown;
  /** プロットの文を出すか。話の画面では時刻・場所・人物だけを出し、文はプロットの画面で読む */
  withText?: boolean;
  /** 行と一緒に受けた名前(`RecordResponse.labels`)。人物の選択肢(上限 2000 件)に無い人物の名前に使う */
  labels?: Labels;
};

/** プロット一件のカード。閲覧専用で、直すのはそのプロットの画面 */
export function PlotCard({ plot, label, showStory, at, withText = true, labels }: CardProps) {
  const openPage = useOpenPage();
  const characterIds = (plot.character_ids as number[] | null) ?? [];
  const mentionedIds = (plot.mentioned_character_ids as number[] | null) ?? [];
  // 上位のプロットにも、そのプロットから作った話が付いていることがある
  const episodeId = plot.episode_id as number | null;
  const text = (plot.text as string | null) ?? "";
  const start = plot.start as string | null;
  const end = plot.end as string | null;

  return (
    <div className="panel plot-card">
      <div className="plot-card-head">
        <span className="plot-card-depth">{label}</span>
        <span className="plot-card-title">
          <NameId name={plot.name} id={plot.id} />
        </span>
        <span className="spacer" />
        <button type="button" onClick={(e) => openPage(`/tables/plot/${plot.id}`, e)}>
          {T.plotEpisode.openPlot}
        </button>
      </div>
      <dl className="plot-card-facts">
        <dt>{T.upperPlot.time}</dt>
        <dd>{start ? `${start}${end ? ` 〜 ${end}` : ""}` : none}</dd>
        <dt>{T.upperPlot.location}</dt>
        <dd>
          {plot.location_id == null ? none : (
            <Link href={`/tables/location/${plot.location_id}`}>
              <OptionName table="location" id={plot.location_id} />
            </Link>
          )}
        </dd>
        <dt>{T.upperPlot.characters}</dt>
        <dd>
          <EpisodeCharacterRelations characterIds={characterIds} start={at} fallbackLabels={labels?.character_ids} collapsible />
        </dd>
        {mentionedIds.length > 0 && (
          <>
            <dt>{T.upperPlot.mentioned}</dt>
            <dd>
              {mentionedIds.map((id, i) => (
                <span key={id}>
                  {i > 0 && " / "}
                  <OptionName table="character" id={id} fallback={labels?.mentioned_character_ids?.[String(id)]} />
                </span>
              ))}
            </dd>
          </>
        )}
        {episodeId != null && (
          <>
            <dt>{T.upperPlot.episode}</dt>
            <dd>
              <Link href={`/tables/episode/${episodeId}`}>{T.upperPlot.episodeId(episodeId)}</Link>
            </dd>
          </>
        )}
        {showStory && (
          <>
            <dt>{T.upperPlot.story}</dt>
            <dd>
              <Link href={`/tables/story/${plot.story_id}`}>
                <OptionName table="story" id={plot.story_id} />
              </Link>
              {plot.custom_stamp_id != null && (
                <span className="hint">
                  {" "}· <OptionName table="custom_stamp" id={plot.custom_stamp_id} />
                </span>
              )}
            </dd>
          </>
        )}
      </dl>
      {withText && (
        <div className="plot-card-text markdown-preview">
          {text === "" ? <span className="hint">{T.record.emptySection}</span> : <ReactMarkdown remarkPlugins={markdownPlugins}>{text}</ReactMarkdown>}
        </div>
      )}
    </div>
  );
}

/** 開いたプロットの親をたどった一番上までのプロット(`related.upper_plots`。近い順で、`depth` が何段上か)を、
 * 一件一枚のカードで並べる。親はいくつも持てるので、同じ段に何枚も並ぶことがある。
 * 場面を書くときは上位のプロットの流れも読むので、全部を並べる。閲覧専用で、直すのはそれぞれのプロットの画面。上位が無ければ何も出さない */
export default function UpperPlots({ plots, storyId, at }: { plots: Rec[]; storyId: unknown; at: unknown }) {
  if (plots.length === 0) return null;
  return (
    <div className="plot-cards">
      <div className="plot-cards-head">
        <span className="context-title">{T.upperPlot.title(plots.length)}</span>
        <span className="hint">{T.upperPlot.readOnly}</span>
      </div>
      {plots.map((plot) => (
        <PlotCard key={String(plot.id)} plot={plot} label={T.upperPlot.depth(Number(plot.depth))} showStory={plot.story_id !== storyId} at={at} />
      ))}
    </div>
  );
}
