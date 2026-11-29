"use client";

import EpisodeFields, { type EpisodeDraft } from "@/components/EpisodeFields";
import type { OpenModifiers } from "@/lib/openPage";
import { T } from "@/lib/text";

/** 枠で書いている話。id が null なら、空いた所を押して足す話(足したあとは足した話の id)。saved は db の値(足す話は null) */
export type EpisodePanelState = { id: number | null; label: string; saved: EpisodeDraft | null; draft: EpisodeDraft };

type Props = {
  panel: EpisodePanelState;
  /** 足す話の作品の名前 */
  storyName: string;
  error: string | null;
  saving: boolean;
  canSave: boolean;
  onChange: (draft: EpisodeDraft) => void;
  onSave: () => void;
  onClose: () => void;
  /** 足す話なら話を足すフォームへ、直す話なら話のページへ移る */
  onOpenPage: (e: OpenModifiers) => void;
};

/** 見取り図・フォーカスの真ん中の三分の一の、話を足す・直す枠。時刻・タイトル・プロットを直して保存する */
export default function EpisodePanel({ panel, storyName, error, saving, canSave, onChange, onSave, onClose, onOpenPage }: Props) {
  const adding = panel.id === null;
  return (
    <aside className="overview-panel">
      <section className="overview-panel-section">
        <div className="overview-panel-head">
          <h2>{panel.label}</h2>
          <button type="button" className="ghost" title={T.close} onClick={onClose} disabled={saving}>
            ×
          </button>
        </div>
        {error && <div className="status error">{error}</div>}
        {adding && <div className="hint">{T.timeline.newEpisodeIn(storyName)}</div>}
        <EpisodeFields value={panel.draft} onChange={onChange} disabled={saving} onSave={canSave ? onSave : undefined} />
        <div className="overview-panel-actions">
          <button type="button" disabled={saving} onClick={onOpenPage}>
            {adding ? T.timeline.openForm : T.openRecord}
          </button>
          <span className="spacer" />
          <button type="button" className="primary" disabled={!canSave} onClick={onSave}>
            {adding ? T.timeline.addEpisode : T.record.save}
          </button>
        </div>
      </section>
    </aside>
  );
}

/** フォーカスで話の枠を開いていないときに、真ん中に出す足し方の案内 */
export function EpisodePanelHint() {
  return (
    <aside className="overview-panel">
      <div className="hint">{T.overview.focusPanelHint}</div>
    </aside>
  );
}
