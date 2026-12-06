"use client";

import { AutoGrowTextarea } from "@/components/FieldInput";
import OpenableText from "@/components/OpenableText";
import StampInput from "@/components/StampInput";
import { T } from "@/lib/text";

/** 話の時刻・タイトル・プロットの書きかけ。時刻は空なら null。title を省けばタイトルの欄を出さない */
export type EpisodeDraft = { start: string | null; end: string | null; title?: string; plot: string };

type Props = {
  value: EpisodeDraft;
  onChange: (value: EpisodeDraft) => void;
  disabled?: boolean;
  /** プロットを画面全体に広げたときの ✓ で保存する */
  onSave?: () => void;
};

/** タイムラインから話を直すときの欄(開始・終了・タイトル・プロット) */
export default function EpisodeFields({ value, onChange, disabled, onSave }: Props) {
  return (
    <>
      <div className="field">
        <label>{T.timeline.start}</label>
        <StampInput value={value.start} onChange={(start) => onChange({ ...value, start })} disabled={disabled} />
      </div>
      <div className="field">
        <label>{T.timeline.end}</label>
        <StampInput value={value.end} onChange={(end) => onChange({ ...value, end })} disabled={disabled} />
      </div>
      {value.title !== undefined && (
        <div className="field">
          <label>{T.timeline.newEpisodeTitle}</label>
          <input
            type="text"
            value={value.title}
            onChange={(e) => onChange({ ...value, title: e.target.value })}
            disabled={disabled}
          />
        </div>
      )}
      {/* プレビューと切り替える欄(MarkdownField)だと、外れたときに高さが変わって下のボタンの押下が外れるので、常に書ける欄にする */}
      <div className="field">
        <label>{T.timeline.newEpisodePlot}</label>
        <OpenableText
          title={T.timeline.newEpisodePlot}
          value={value.plot}
          onChange={(plot) => onChange({ ...value, plot })}
          onSave={onSave}
        >
          <AutoGrowTextarea value={value.plot} onChange={(plot) => onChange({ ...value, plot })} />
        </OpenableText>
      </div>
    </>
  );
}
