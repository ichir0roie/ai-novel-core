"use client";

import Link from "next/link";
import { useState } from "react";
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
  /** 行と一緒に受けた名前(`RecordResponse.labels`)。人物の選択肢(上限 2000 件)に無い人物の名前に使う */
  labels?: Labels;
  /** 閉じて始め、頭を押すと中身を開閉する。閉じているあいだは頭にプロットの名前と期間だけを出す */
  collapsible?: boolean;
};

/** プロット一件のカード。閲覧専用で、直すのはそのプロットの画面 */
export function PlotCard({ plot, label, showStory, at, labels, collapsible = false }: CardProps) {
  const [open, setOpen] = useState(!collapsible);
  const openPage = useOpenPage();
  const characterIds = (plot.character_ids as number[] | null) ?? [];
  const mentionedIds = (plot.mentioned_character_ids as number[] | null) ?? [];
  // 上位のプロットにも、そのプロットから作った話が付いていることがある
  const episodeId = plot.episode_id as number | null;
  const text = (plot.text as string | null) ?? "";
  const start = plot.start as string | null;
  const end = plot.end as string | null;
  const period = start ? `${start}${end ? ` 〜 ${end}` : ""}` : null;
  const heading = (
    <>
      <span className="plot-card-depth">{label}</span>
      <span className="plot-card-title">
        <NameId name={plot.name} id={plot.id} />
      </span>
    </>
  );
  const openButton = (
    <button type="button" onClick={(e) => openPage(`/tables/plot/${plot.id}`, e)}>
      {T.plotEpisode.openPlot}
    </button>
  );

  if (!open) {
    return (
      <div className="panel plot-card">
        <button type="button" className="plot-card-toggle" aria-expanded={false} onClick={() => setOpen(true)}>
          <span className="plot-card-caret" aria-hidden="true">▶</span>
          {heading}
          <span className="plot-card-period">{period ?? none}</span>
        </button>
      </div>
    );
  }
  return (
    <div className="panel plot-card">
      <div className="plot-card-head">
        {collapsible ? (
          <button type="button" className="plot-card-toggle" aria-expanded onClick={() => setOpen(false)}>
            <span className="plot-card-caret" aria-hidden="true">▼</span>
            {heading}
          </button>
        ) : (
          <>
            {heading}
            <span className="spacer" />
          </>
        )}
        {openButton}
      </div>
      <dl className="plot-card-facts">
        <dt>{T.upperPlot.time}</dt>
        <dd>{period ?? none}</dd>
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
              {/* 登場人物と同じく、名前を押すとその人物をプロットの開始の時点で見るモーダルを開く */}
              <EpisodeCharacterRelations
                characterIds={mentionedIds}
                start={at}
                fallbackLabels={labels?.mentioned_character_ids}
                namesOnly
              />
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
      <div className="plot-card-text markdown-preview">
        {text === "" ? <span className="hint">{T.record.emptySection}</span> : <ReactMarkdown remarkPlugins={markdownPlugins}>{text}</ReactMarkdown>}
      </div>
    </div>
  );
}

/** 開いたプロットの親をたどった一番上までのプロット(`related.upper_plots`。近い順で、`depth` が何段上か)を、
 * 一件一枚のカードで並べる。親はいくつも持てるので、同じ段に何枚も並ぶことがある。
 * 場面を書くときは上位のプロットの流れも読むので、全部を並べ、閉じたカード(名前と期間)から要るものだけを開く。閲覧専用で、直すのはそれぞれのプロットの画面。上位が無ければ何も出さない */
export default function UpperPlots({ plots, storyId, at }: { plots: Rec[]; storyId: unknown; at: unknown }) {
  if (plots.length === 0) return null;
  return (
    <div className="plot-cards">
      <div className="plot-cards-head">
        <span className="context-title">{T.upperPlot.title(plots.length)}</span>
        <span className="hint">{T.upperPlot.readOnly}</span>
      </div>
      {plots.map((plot) => (
        <PlotCard key={String(plot.id)} plot={plot} label={T.upperPlot.depth(Number(plot.depth))} showStory={plot.story_id !== storyId} at={at} collapsible />
      ))}
    </div>
  );
}
