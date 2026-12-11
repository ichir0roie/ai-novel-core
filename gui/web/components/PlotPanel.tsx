"use client";

import OpenableText from "@/components/OpenableText";
import StampInput from "@/components/StampInput";
import type { OpenModifiers } from "@/lib/openPage";
import { T } from "@/lib/text";

/** プロットの枠で直す欄の値。start・end は選んだ章の暦の表記 */
export type PlotForm = { name: string; text: string; start: string; end: string | null };
/** 開いたプロット。id が null なら、札の列の空いた所を押して足すプロット。episodeId はプロットから作った話(一対一)。saved は開いたときの値 */
export type PlotEdit = { id: number | null; episodeId: number | null; saved: PlotForm; form: PlotForm };

export const plotFormDirty = (edit: PlotEdit) =>
  (Object.keys(edit.form) as (keyof PlotForm)[]).some((key) => edit.form[key] !== edit.saved[key]);

/** 前後へ移る先のプロット */
type Step = { id: number; name: string; start: string | null };

type Props = {
  edit: PlotEdit;
  /** 時刻の順で、すぐ前・すぐ後のプロット。足すプロットでは両方 null */
  previous: Step | null;
  next: Step | null;
  onStep: (plot: Step, e: OpenModifiers) => void;
  /** 作品・場所・登場人物など、欄の上に一行ずつ出す */
  lines: string[];
  error: string | null;
  saving: boolean;
  canSave: boolean;
  onChange: (form: PlotForm) => void;
  onSave: () => void;
  onDelete: () => void;
  /** このプロットから話を作る(話の付いていないプロットだけ) */
  onCreateEpisode: () => void;
  onClose: () => void;
  onOpenPage: (e: OpenModifiers) => void;
  /** プロットから作った話のページへ移る */
  onOpenEpisode: (episodeId: number, e: OpenModifiers) => void;
};

/**
 * プロットの名前・時刻・本文を直す・足す、画面の右に開く枠。見取り図(札を押す)と、PC の幅のプロットの一覧(行を押す)が開く。
 * 札の列・一覧は開いたまま動かせ、別の札・行を押せば枠の中身が替わる。
 * プロットから話を作り、作った話を開ける。話の付かないプロットだけ消せる
 */
export default function PlotPanel({
  edit,
  previous,
  next,
  onStep,
  lines,
  error,
  saving,
  canSave,
  onChange,
  onSave,
  onDelete,
  onCreateEpisode,
  onClose,
  onOpenPage,
  onOpenEpisode,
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
        {edit.episodeId !== null && (
          <button type="button" onClick={(e) => edit.episodeId !== null && onOpenEpisode(edit.episodeId, e)}>
            {T.plotEpisode.open}
          </button>
        )}
        {bare && (
          // 話はプロットの名前・時刻を題・時刻にするので、書きかけを保存してから作る
          <button
            type="button"
            disabled={saving || dirty}
            title={dirty ? T.plotEpisode.saveFirst : undefined}
            onClick={onCreateEpisode}
          >
            {T.plotEpisode.create}
          </button>
        )}
        <button type="button" className="primary" disabled={!canSave} onClick={onSave}>
          {adding ? T.overview.addPlot : T.record.save}
        </button>
      </div>
    </aside>
  );
}
