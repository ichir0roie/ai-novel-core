"use client";

import { ChoicePicker } from "@/components/Picker";
import { useOptions } from "@/components/ReferenceSelect";
import { shareChapter } from "@/lib/chapter";
import { T } from "@/lib/text";

/** 画面を章で絞る欄。選んだ章(絞らないことも)は、全部の画面の既定になる */
export default function ChapterPicker({ value, onChange }: { value: number | null; onChange: (id: number | null) => void }) {
  const chapters = useOptions("story");
  return (
    <div className="hint timeline-filter">
      {T.chapter.label}
      <ChoicePicker
        title={T.chapter.label}
        choices={chapters.map((o) => ({ value: o.id, label: T.nameId(o.label, o.id) }))}
        value={value}
        onChange={(id) => {
          shareChapter(id);
          onChange(id);
        }}
        emptyLabel={T.chapter.all}
        placeholder={value === null ? T.chapter.all : T.idMark(value)}
      />
    </div>
  );
}
