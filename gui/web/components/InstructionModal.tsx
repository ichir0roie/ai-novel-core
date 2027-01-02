"use client";

import { useState } from "react";
import Modal from "./Modal";
import OpenableText from "./OpenableText";
import { useSaveShortcut } from "@/lib/saving";
import { T } from "@/lib/text";
import { useUnsaved } from "@/lib/unsaved";

type Props = {
  /** 指示がどこへ足されるか(作品と話で違う) */
  note: string;
  value: string;
  error: string | null;
  onClose: () => void;
  /** 保存できたら true */
  onSave: (text: string) => Promise<boolean>;
};

/** 作品・話の AI への指示(instruction)を、ふだんの画面には出さずにモーダルで直す。保存はこの欄だけを送る。 */
export default function InstructionModal({ note, value, error, onClose, onSave }: Props) {
  const [draft, setDraft] = useState(value);
  const [busy, setBusy] = useState(false);
  const dirty = draft !== value;
  useUnsaved(dirty ? ["instruction"] : []);

  const close = () => {
    if (!dirty || window.confirm(T.styleEditor.discard)) onClose();
  };

  const save = async () => {
    setBusy(true);
    const ok = await onSave(draft);
    setBusy(false);
    if (ok) onClose();
  };

  useSaveShortcut(() => void save(), !busy && dirty);

  return (
    <Modal
      title={T.instruction.title}
      onClose={close}
      actions={
        <>
          <span className="meta">{dirty ? T.styleEditor.unsaved : T.record.noChanges}</span>
          <span className="spacer" />
          {error && <span className="status error">{error}</span>}
          <button type="button" onClick={close} disabled={busy}>
            {T.create.cancel}
          </button>
          <button type="button" className="primary" onClick={() => void save()} disabled={busy || !dirty}>
            {T.record.save}
          </button>
        </>
      }
    >
      <p className="hint">{note}</p>
      <OpenableText title={T.instruction.title} value={draft} onChange={setDraft} onSave={() => void save()}>
        <textarea className="instruction-input" autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} />
      </OpenableText>
    </Modal>
  );
}
