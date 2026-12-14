"use client";

import Link from "next/link";
import ReactMarkdown from "react-markdown";
import { markdownPlugins } from "@/lib/markdown";
import EpisodeCharacterRelations from "@/components/EpisodeCharacterRelations";
import NameId from "@/components/NameId";
import { useOptions } from "@/components/ReferenceSelect";
import type { Rec } from "@/lib/api";
import { useOpenPage } from "@/lib/openPage";
import { T } from "@/lib/text";

/** 選択肢から名前を引いて、名前と id を出す。選択肢が読めるまでは id だけ */
function OptionName({ table, id }: { table: string; id: unknown }) {
  const options = useOptions(table);
  const label = options.find((o) => o.id === Number(id))?.label;
  return <NameId name={label} id={id} />;
}

const none = <span className="hint">—</span>;

type CardProps = {
  plot: Rec;
  /** 話のプロットから何段上か(0 が話のプロット) */
  depth: number;
  /** 作品を出すか(話のプロットと、話と違う作品のプロットだけに出す) */
  showStory: boolean;
  /** 歳と関係は、どのプロットでも話の開始の時点で数える */
  episodeStart: unknown;
};

/** プロット一件のカード。閲覧専用で、直すのはプロットの画面 */
function PlotCard({ plot, depth, showStory, episodeStart }: CardProps) {
  const openPage = useOpenPage();
  const characterIds = (plot.character_ids as number[] | null) ?? [];
  const mentionedIds = (plot.mentioned_character_ids as number[] | null) ?? [];
  // 上位のプロットにも、そのプロットから作った話が付いていることがある(話のプロット自身の話はこの話なので出さない)
  const episodeId = depth === 0 ? null : (plot.episode_id as number | null);
  const text = (plot.text as string | null) ?? "";
  const start = plot.start as string | null;
  const end = plot.end as string | null;

  return (
    <div className={`panel plot-card ${depth === 0 ? "own" : ""}`}>
      <div className="plot-card-head">
        <span className="plot-card-depth">{T.episodePlot.depth(depth)}</span>
        <span className="plot-card-title">
          <NameId name={plot.name} id={plot.id} />
        </span>
        <span className="spacer" />
        <button type="button" onClick={(e) => openPage(`/tables/plot/${plot.id}`, e)}>
          {T.plotEpisode.openPlot}
        </button>
      </div>
      <dl className="plot-card-facts">
        <dt>{T.episodePlot.time}</dt>
        <dd>{start ? `${start}${end ? ` 〜 ${end}` : ""}` : none}</dd>
        <dt>{T.episodePlot.location}</dt>
        <dd>
          {plot.location_id == null ? none : (
            <Link href={`/tables/location/${plot.location_id}`}>
              <OptionName table="location" id={plot.location_id} />
            </Link>
          )}
        </dd>
        <dt>{T.episodePlot.characters}</dt>
        <dd>
          <EpisodeCharacterRelations characterIds={characterIds} start={episodeStart} collapsible />
        </dd>
        {mentionedIds.length > 0 && (
          <>
            <dt>{T.episodePlot.mentioned}</dt>
            <dd>
              {mentionedIds.map((id, i) => (
                <span key={id}>
                  {i > 0 && " / "}
                  <OptionName table="character" id={id} />
                </span>
              ))}
            </dd>
          </>
        )}
        {episodeId != null && (
          <>
            <dt>{T.episodePlot.episode}</dt>
            <dd>
              <Link href={`/tables/episode/${episodeId}`}>{T.episodePlot.episodeId(episodeId)}</Link>
            </dd>
          </>
        )}
        {showStory && (
          <>
            <dt>{T.episodePlot.story}</dt>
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
      <div className="plot-card-text markdown-preview">
        {text === "" ? <span className="hint">{T.record.emptySection}</span> : <ReactMarkdown remarkPlugins={markdownPlugins}>{text}</ReactMarkdown>}
      </div>
    </div>
  );
}

/** 話のプロットと、親をたどった一番上までのプロット(`related.plot_chain`。近い順で、`depth` が話のプロットから何段上か)を、
 * 一件一枚のカードで並べる。親はいくつも持てるので、同じ段に何枚も並ぶことがある。
 * 話を書くときは上位のプロットの流れも読むので、全部を並べる。閲覧専用で、話の口はプロットを書かないので話の画面からは直さない。 */
export default function EpisodePlots({ plots, episodeStart }: { plots: Rec[]; episodeStart: unknown }) {
  const episodeStoryId = plots[0]?.story_id;
  return (
    <div className="plot-cards">
      <div className="plot-cards-head">
        <span className="context-title">{T.episodePlot.title(plots.length)}</span>
        <span className="hint">{T.episodePlot.readOnly}</span>
      </div>
      {plots.map((plot) => (
        <PlotCard
          key={String(plot.id)}
          plot={plot}
          depth={Number(plot.depth)}
          showStory={plot.depth === 0 || plot.story_id !== episodeStoryId}
          episodeStart={episodeStart}
        />
      ))}
    </div>
  );
}
