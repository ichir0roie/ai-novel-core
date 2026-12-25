"use client";

import { useState } from "react";
import { withoutRuby } from "@/lib/ruby";
import { T } from "@/lib/text";
import { AutoGrowTextarea } from "./FieldInput";
import OpenableText from "./OpenableText";
import RubyText from "./RubyText";

type Props = {
  value: string;
  /** 保存してある、ルビ付きの文 */
  rubyText?: string;
  onChange: (value: string) => void;
  title: string;
  label?: string;
  onSave?: () => void;
  onRefresh?: () => Promise<void>;
};

/** 話の本文の欄。地の文なのでマークダウンにせずそのまま書き、ルビを付けた形で読む切り替えを上に置く。 */
export default function EpisodeText({ value, rubyText, onChange, title, label, onSave, onRefresh }: Props) {
  const [reading, setReading] = useState(false);
  // 書きかけの文・まだルビ付きの文の無い話は、本文をそのまま読む(ルビは保存したときに付く)
  const saved = rubyText !== undefined && withoutRuby(rubyText) === withoutRuby(value);
  const preview = <RubyText text={saved ? rubyText : value} />;
  return (
    <OpenableText title={title} label={label} value={value} onChange={onChange} onSave={onSave} onRefresh={onRefresh} preview={preview}>
      <div className="episode-text-tools">
        <button type="button" aria-pressed={reading} title={reading ? T.ruby.writeHint : T.ruby.readHint} onClick={() => setReading(!reading)}>
          {reading ? T.ruby.write : T.ruby.read}
        </button>
      </div>
      {reading ? (
        <div className="section markdown-preview auto episode-text-read">{preview}</div>
      ) : (
        <AutoGrowTextarea className="section" value={value} onChange={onChange} />
      )}
    </OpenableText>
  );
}
