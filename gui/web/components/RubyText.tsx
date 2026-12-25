import { rubyParts } from "@/lib/ruby";

/** 本文を、ルビの印(`lib/ruby.ts`)をルビにして出す。 */
export default function RubyText({ text }: { text: string }) {
  return (
    <span className="ruby-text">
      {rubyParts(text).map((part, index) =>
        part.ruby === null ? (
          part.text
        ) : (
          <ruby key={index}>
            {part.text}
            <rt>{part.ruby}</rt>
          </ruby>
        ),
      )}
    </span>
  );
}
