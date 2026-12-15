"use client";

import EpisodeCharacters from "@/components/EpisodeCharacters";
import OpenableText from "@/components/OpenableText";
import StampInput from "@/components/StampInput";
import TreeReferenceSelect from "@/components/TreeReferenceSelect";
import type { OpenModifiers } from "@/lib/openPage";
import { T } from "@/lib/text";

/** プロットの枠で直す欄の値。start・end は選んだ章の暦の表記。mentioned_character_ids は登場せず名前だけ出る人物 */
export type PlotForm = {
  name: string;
  text: string;
  start: string;
  end: string | null;
  location_id: number | null;
  character_ids: number[];
  mentioned_character_ids: number[];
};
/** 開いたプロット。id が null なら、札の列の空いた所を押して足すプロット。episodeId はプロットから作った話(一対一)。saved は開いたときの値 */
export type PlotEdit = { id: number | null; episodeId: number | null; saved: PlotForm; form: PlotForm };

const sameValue = (a: unknown, b: unknown) =>
  Array.isArray(a) && Array.isArray(b) ? a.length === b.length && a.every((v, i) => v === b[i]) : a === b;

/** 開いたときから変えた欄 */
export const changedPlotKeys = (edit: PlotEdit) =>
  (Object.keys(edit.form) as (keyof PlotForm)[]).filter((key) => !sameValue(edit.form[key], edit.saved[key]));

export const plotFormDirty = (edit: PlotEdit) => changedPlotKeys(edit).length > 0;

/** 前後へ移る先のプロット */
type Step = { id: number; name: string; start: string | null };

type Props = {
  edit: PlotEdit;
  /** 時刻の順で、すぐ前・すぐ後のプロット。足すプロットでは両方 null */
  previous: Step | null;
  next: Step | null;
  onStep: (plot: Step, e: OpenModifiers) => void;
  /** 作品・親子など、欄の上に一行ずつ出す */
  lines: string[];
  /** プロットの作品。登場人物を選ぶモーダルが、この作品に出てくる人物を先に並べる */
  storyId: number | null;
  error: string | null;
  saving: boolean;
  canSave: boolean;
  onChange: (form: PlotForm) => void;
  onSave: () => void;
  onDelete: () => void;
  onClose: () => void;
  onOpenPage: (e: OpenModifiers) => void;
  /** プロットの話のページへ移る。話が無ければ作ってから(`openPlotEpisode`) */
  onEpisode: (e: OpenModifiers) => void;
};

/**
 * プロットの名前・時刻・場所・登場人物・本文を直す・足す、画面の右に開く枠。見取り図(札を押す)と、PC の幅のプロットの一覧(行を押す)が開く。
 * 札の列・一覧は開いたまま動かせ、別の札・行を押せば枠の中身が替わる。
 * プロットの話を開ける(話が無ければ作ってから開く)。話の付かないプロットだけ消せる
 */
export default function PlotPanel({
  edit,
  previous,
  next,
  onStep,
  lines,
  storyId,
  error,
  saving,
  canSave,
  onChange,
  onSave,
  onDelete,
  onClose,
  onOpenPage,
  onEpisode,
}: Props) {
  const adding = edit.id === null;
  // 話の付かない、すでにあるプロット
  const bare = !adding && edit.episodeId === null;
  const { form } = edit;
  const dirty = plotFormDirty(edit);
  return (
    <aside className="side-panel" aria-label={T.overview.plotPanel}>
      <div className="side-panel-head">
        <h2>{adding ? T.overview.newPlot : T.nameId(edit.saved.name, edit.id)}</h2>
        <span className="side-panel-step">
          {!adding &&
            (
              [
                [previous, T.record.previous, T.record.noPreviousPlot],
                [next, T.record.next, T.record.noNextPlot],
              ] as const
            ).map(([plot, label, none]) => (
              <button
                key={label}
                type="button"
                className="ghost"
                disabled={!plot || saving}
                title={plot ? `${T.nameId(plot.name, plot.id)}${plot.start ? ` — ${plot.start}` : ""}` : none}
                onClick={(e) => plot && onStep(plot, e)}
              >
                {label}
              </button>
            ))}
          <button type="button" className="ghost" onClick={onClose} title={T.close}>
            ×
          </button>
        </span>
      </div>
      <div className="side-panel-body">
        {lines.filter(Boolean).length > 0 && <div className="timeline-sheet">{lines.filter(Boolean).join("\n")}</div>}
        {error && <div className="status error">{error}</div>}
        <div className="field">
          <label>{T.overview.plotName}</label>
          <input type="text" value={form.name} onChange={(e) => onChange({ ...form, name: e.target.value })} disabled={saving} />
        </div>
        <div className="side-panel-stamps">
          <div className="field">
            <label>{T.timeline.start}</label>
            <StampInput value={form.start} onChange={(start) => start && onChange({ ...form, start })} disabled={saving} />
          </div>
          <div className="field">
            <label>{T.timeline.end}</label>
            <StampInput value={form.end} onChange={(end) => onChange({ ...form, end })} disabled={saving} />
          </div>
        </div>
        <div className="field">
          <label>{T.overview.plotLocation}</label>
          <TreeReferenceSelect
            table="location"
            value={form.location_id}
            nullable
            onChange={(location_id) => onChange({ ...form, location_id })}
            disabled={saving}
            title={T.overview.plotLocation}
          />
        </div>
        {(
          [
            ["character_ids", T.overview.plotCharacters, T.episodeCharacters.plotModalTitle],
            ["mentioned_character_ids", T.overview.plotMentioned, T.episodeCharacters.plotMentionedModalTitle],
          ] as const
        ).map(([key, label, modalTitle]) => (
          <div key={key} className="field">
            <label>{label}</label>
            {/* 並んだ名前を押すと、その人物をプロットの開始の時点で見るモーダルを開く */}
            <div className="episode-characters-field">
              <EpisodeCharacters
                characterIds={form[key]}
                onChange={(ids) => onChange({ ...form, [key]: ids })}
                episodeStart={form.start}
                episodeStoryId={storyId}
                modalTitle={modalTitle}
                disabled={saving}
              />
            </div>
          </div>
        ))}
        <div className="field side-panel-text">
          <label>{T.overview.plotText}</label>
          <OpenableText
            title={T.overview.plotText}
            value={form.text}
            onChange={(text) => onChange({ ...form, text })}
            onSave={canSave ? onSave : undefined}
          >
            <textarea value={form.text} onChange={(e) => onChange({ ...form, text: e.target.value })} disabled={saving} />
          </OpenableText>
        </div>
      </div>
      <div className="side-panel-actions">
        {bare && (
          <button type="button" className="danger" disabled={saving} onClick={onDelete}>
            {T.overview.deletePlot}
          </button>
        )}
        <span className="spacer" />
        {!adding && (
          <button type="button" onClick={onOpenPage}>
            {T.openRecord}
          </button>
        )}
        {!adding && (
          // 話はプロットの名前・時刻を題・時刻にするので、話をまだ作っていなければ書きかけを保存してから作る
          <button
            type="button"
            disabled={saving || (bare && dirty)}
            title={bare && dirty ? T.plotEpisode.saveFirst : undefined}
            onClick={onEpisode}
          >
            {bare ? T.plotEpisode.create : T.plotEpisode.open}
          </button>
        )}
        <button type="button" className="primary" disabled={!canSave} onClick={onSave}>
          {adding ? T.overview.addPlot : T.record.save}
        </button>
      </div>
    </aside>
  );
}
