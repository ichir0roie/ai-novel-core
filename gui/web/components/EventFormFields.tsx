"use client";

import ImportanceField from "@/components/ImportanceField";
import OpenableText from "@/components/OpenableText";
import { T } from "@/lib/text";

/** 出来事のモーダルで直す欄の値 */
export type EventForm = { name: string; text: string; importance: number };

type Props = {
  value: EventForm;
  onChange: (next: EventForm) => void;
  disabled: boolean;
  /** 本文を全画面で書いているときの保存。保存できないときは undefined */
  onSave?: () => void;
};

/** 出来事のモーダル(出来事のタイムライン・見取り図)の、重視度・名前・本文の欄 */
export default function EventFormFields({ value, onChange, disabled, onSave }: Props) {
  return (
    <>
      <ImportanceField
        value={value.importance}
        onChange={(importance) => onChange({ ...value, importance })}
        disabled={disabled}
      />
      <div className="field">
        <label>{T.eventTimeline.name}</label>
        <input
          type="text"
          value={value.name}
          onChange={(e) => onChange({ ...value, name: e.target.value })}
          disabled={disabled}
        />
      </div>
      <div className="field">
        <label>{T.eventTimeline.text}</label>
        <OpenableText
          title={T.eventTimeline.text}
          value={value.text}
          onChange={(text) => onChange({ ...value, text })}
          onSave={onSave}
        >
          <textarea value={value.text} onChange={(e) => onChange({ ...value, text: e.target.value })} disabled={disabled} />
        </OpenableText>
      </div>
    </>
  );
}
