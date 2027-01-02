"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import PlotPanel, { changedPlotKeys, plotFormDirty, type PlotEdit, type PlotForm } from "@/components/PlotPanel";
import { invalidateOptions } from "@/components/ReferenceSelect";
import { deletePlot, getRecord, labelOf, updateRecord, type PlotNeighbors, type Rec, type RecordResponse } from "@/lib/api";
import { inNewTab, useOpenPage, type OpenModifiers } from "@/lib/openPage";
import { openPlotEpisode } from "@/lib/plotEpisode";
import { useSaveShortcut } from "@/lib/saving";
import { CalendarProvider, useRowScope } from "@/lib/scope";
import { T } from "@/lib/text";
import { useUnsaved } from "@/lib/unsaved";

type Props = {
  plotId: number;
  /** 書きかけがあるかを知らせる。別の行を押したときに、捨ててよいかを親が尋ねるのに使う */
  onDirty: (dirty: boolean) => void;
  /** 前後のプロットへ移る(書きかけを捨ててよいかは枠が尋ね終えている) */
  onStep: (plotId: number, e: OpenModifiers) => void;
  /** 保存・話を作る・消すで行が変わった。一覧を読み直す */
  onChanged: () => void;
  onClose: () => void;
};

const formOf = (record: Rec): PlotForm => ({
  name: (record.name as string | null) ?? "",
  text: (record.text as string | null) ?? "",
  start: (record.start as string | null) ?? "",
  end: (record.end as string | null) ?? null,
  location_id: (record.location_id as number | null) ?? null,
  character_ids: (record.character_ids as number[] | undefined) ?? [],
  mentioned_character_ids: (record.mentioned_character_ids as number[] | undefined) ?? [],
});

/**
 * 一覧(PC の幅)で押したプロットを、見取り図と同じ右の枠(`PlotPanel`)で開く。
 * 行はプロットの画面と同じ口で読み書きし、時刻はプロットの作品の暦で出し入れする。前後はプロットの画面と同じ並び(同じ作品の時刻の順)
 */
export default function PlotRecordPanel({ plotId, onDirty, onStep, onChanged, onClose }: Props) {
  const router = useRouter();
  const openPage = useOpenPage();
  const scope = useRowScope("plot", plotId);
  const [loaded, setLoaded] = useState<RecordResponse | null>(null);
  const [edit, setEdit] = useState<PlotEdit | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const receive = (result: RecordResponse) => {
    const form = formOf(result.record);
    setLoaded(result);
    setEdit({ id: Number(result.record.id), episodeId: (result.record.episode_id as number | null) ?? null, saved: form, form });
  };

  const load = useCallback(async () => {
    setError(null);
    try {
      receive(await getRecord("plot", plotId));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [plotId]);

  useEffect(() => {
    setLoaded(null);
    setEdit(null);
    void load();
  }, [load]);

  const dirty = !!edit && plotFormDirty(edit);
  useEffect(() => onDirty(dirty), [dirty, onDirty]);
  useUnsaved(edit ? changedPlotKeys(edit) : []);
  const canSave = dirty && !saving && !!edit?.form.name.trim();

  const confirmLeave = (e?: OpenModifiers) =>
    !dirty || inNewTab(e) || window.confirm(T.overview.confirmDiscardPlot);

  const write = async (run: () => Promise<void>) => {
    setSaving(true);
    setError(null);
    try {
      await run();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const save = () =>
    write(async () => {
      if (!edit || !canSave) return;
      const changes = Object.fromEntries(changedPlotKeys(edit).map((key) => [key, edit.form[key]]));
      receive(await updateRecord("plot", plotId, changes));
      invalidateOptions("plot");
      if (edit.episodeId !== null) invalidateOptions("episode");
      onChanged();
    });

  useSaveShortcut(() => void save(), canSave);

  /** 話のページへ移る(話が無ければ作ってから)。別タブで開いたときは、この枠と一覧に作った話を映す */
  const goToEpisode = (e: OpenModifiers) => {
    if (!confirmLeave(e)) return;
    void write(async () => {
      const episode = await openPlotEpisode(plotId, e, (href) => router.push(href));
      if (!episode.created) return;
      invalidateOptions("episode");
      onChanged();
      if (inNewTab(e)) await load();
    });
  };

  const remove = () => {
    if (!edit || !window.confirm(T.overview.confirmDeletePlot(T.nameId(edit.saved.name, plotId)))) return;
    void write(async () => {
      await deletePlot(plotId);
      invalidateOptions("plot");
      onDirty(false);
      onChanged();
      onClose();
    });
  };

  if (!edit || !loaded || !scope) {
    return (
      <aside className="side-panel" aria-label={T.overview.plotPanel}>
        <div className="side-panel-head">
          <h2>{T.nameId(null, plotId)}</h2>
          <button type="button" className="ghost" onClick={onClose} title={T.close}>
            ×
          </button>
        </div>
        <div className="side-panel-body">{error ? <div className="status error">{error}</div> : <div className="status info">{T.loading}</div>}</div>
      </aside>
    );
  }

  const { record, labels } = loaded;
  const neighbors = (loaded.related?.neighbors as PlotNeighbors | undefined) ?? null;
  return (
    <CalendarProvider calendar={scope.calendar}>
      <PlotPanel
        edit={edit}
        previous={neighbors?.previous ?? null}
        next={neighbors?.next ?? null}
        onStep={(plot, e) => confirmLeave(e) && onStep(plot.id, e)}
        lines={[labelOf(labels, "story_id", record.story_id)]}
        storyId={(record.story_id as number | null) ?? null}
        error={error}
        saving={saving}
        canSave={canSave}
        onChange={(form) => setEdit((p) => (p ? { ...p, form } : p))}
        onSave={() => void save()}
        onDelete={remove}
        onClose={() => confirmLeave() && onClose()}
        onOpenPage={(e) => openPage(`/tables/plot/${plotId}`, e)}
        onEpisode={goToEpisode}
      />
    </CalendarProvider>
  );
}
