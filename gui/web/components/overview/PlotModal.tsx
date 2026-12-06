"use client";

import Modal from "@/components/Modal";
import OpenableText from "@/components/OpenableText";
import type { OpenModifiers } from "@/lib/openPage";
import { T } from "@/lib/text";

/** プロットの枠で直す欄の値 */
export type PlotForm = { name: string; text: string };
/** 開いたプロット。id が null なら、プロットの列の空いた所を押して足すプロット(start は押した時刻)。saved は開いたときの値 */
export type PlotEdit = { id: number | null; start: string; saved: PlotForm; form: PlotForm };

type Props = {
  edit: PlotEdit;
  /** 時刻・場所・登場人物など、欄の上に一行ずつ出す */
  lines: string[];
  error: string | null;
  saving: boolean;
  canSave: boolean;
  onChange: (form: PlotForm) => void;
  onSave: () => void;
  onDelete: () => void;
  onClose: () => void;
  onOpenPage: (e: OpenModifiers) => void;
};

/** 見取り図で押した、話の付かないプロットの名前と本文を直す・足すモーダル */
export default function PlotModal({ edit, lines, error, saving, canSave, onChange, onSave, onDelete, onClose, onOpenPage }: Props) {
  const adding = edit.id === null;
  const { form } = edit;
  return (
    <Modal
      title={adding ? T.overview.newPlot : T.nameId(form.name, edit.id)}
      onClose={onClose}
      actions={
        <>
          {!adding && (
            <button type="button" className="danger" disabled={saving} onClick={onDelete}>
              {T.overview.deletePlot}
            </button>
          )}
          <span className="spacer" />
          <button type="button" onClick={onClose}>
            {T.close}
          </button>
          {!adding && (
            <button type="button" onClick={onOpenPage}>
              {T.openRecord}
            </button>
          )}
          <button type="button" className="primary" disabled={!canSave} onClick={onSave}>
            {adding ? T.overview.addPlot : T.record.save}
          </button>
        </>
      }
    >
      <div className="timeline-sheet">{lines.filter(Boolean).join("\n")}</div>
      {error && <div className="status error">{error}</div>}
      <div className="field">
        <label>{T.overview.plotName}</label>
        <input type="text" value={form.name} onChange={(e) => onChange({ ...form, name: e.target.value })} disabled={saving} />
      </div>
      <div className="field">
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
    </Modal>
  );
}
