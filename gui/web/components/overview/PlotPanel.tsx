"use client";

import OpenableText from "@/components/OpenableText";
import StampInput from "@/components/StampInput";
import { T } from "@/lib/text";

/** 足すプロットの欄の値。start・end は選んだ章の暦の表記 */
export type PlotForm = { name: string; text: string; start: string; end: string | null };
/** 札の列の空いた所を押して足すプロット。saved は開いたときの値 */
export type PlotEdit = { saved: PlotForm; form: PlotForm };

export const plotFormDirty = (edit: PlotEdit) =>
  (Object.keys(edit.form) as (keyof PlotForm)[]).some((key) => edit.form[key] !== edit.saved[key]);

type Props = {
  edit: PlotEdit;
  /** 作品・親子など、欄の上に一行ずつ出す */
  lines: string[];
  error: string | null;
  saving: boolean;
  canSave: boolean;
  onChange: (form: PlotForm) => void;
  onSave: () => void;
  onClose: () => void;
};

/**
 * 見取り図の札の列の空いた所を押して、その時刻にプロットを足す、画面の右に開く枠。
 * すでにあるプロットはこの枠では開かず、一覧と同じプロットのページ(`/tables/plot/<id>`)で開く
 */
export default function PlotPanel({ edit, lines, error, saving, canSave, onChange, onSave, onClose }: Props) {
  const { form } = edit;
  return (
    <aside className="overview-side" aria-label={T.overview.plotPanel}>
      <div className="overview-side-head">
        <h2>{T.overview.newPlot}</h2>
        <button type="button" className="ghost" onClick={onClose} title={T.close}>
          ×
        </button>
      </div>
      <div className="overview-side-body">
        {lines.filter(Boolean).length > 0 && <div className="timeline-sheet">{lines.filter(Boolean).join("\n")}</div>}
        {error && <div className="status error">{error}</div>}
        <div className="field">
          <label>{T.overview.plotName}</label>
          <input type="text" value={form.name} onChange={(e) => onChange({ ...form, name: e.target.value })} disabled={saving} />
        </div>
        <div className="overview-side-stamps">
          <div className="field">
            <label>{T.timeline.start}</label>
            <StampInput value={form.start} onChange={(start) => start && onChange({ ...form, start })} disabled={saving} />
          </div>
          <div className="field">
            <label>{T.timeline.end}</label>
            <StampInput value={form.end} onChange={(end) => onChange({ ...form, end })} disabled={saving} />
          </div>
        </div>
        <div className="field overview-side-text">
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
      <div className="overview-side-actions">
        <span className="spacer" />
        <button type="button" className="primary" disabled={!canSave} onClick={onSave}>
          {T.overview.addPlot}
        </button>
      </div>
    </aside>
  );
}
