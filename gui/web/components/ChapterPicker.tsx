"use client";

import { ChoicePicker } from "@/components/Picker";
import { useOptions } from "@/components/ReferenceSelect";
import { shareChapter } from "@/lib/chapter";
import { T } from "@/lib/text";

type Props = {
  value: number | null;
  onChange: (id: number | null) => void;
  /** 選んだ章(絞らないことも)を、画面で共有する既定にするか */
  share?: boolean;
};

/** 画面を章で絞る欄 */
export default function ChapterPicker({ value, onChange, share = true }: Props) {
  const chapters = useOptions("story");
  return (
    <div className="hint timeline-filter">
      {T.chapter.label}
      <ChoicePicker
        title={T.chapter.label}
        choices={chapters.map((o) => ({ value: o.id, label: T.nameId(o.label, o.id) }))}
        value={value}
        onChange={(id) => {
          if (share) shareChapter(id);
          onChange(id);
        }}
        emptyLabel={T.chapter.all}
        placeholder={value === null ? T.chapter.all : T.idMark(value)}
      />
    </div>
  );
}
