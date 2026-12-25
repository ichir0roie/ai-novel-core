// 本文のルビの書き方。`｜親文字《ルビ》`(縦棒は半角でもよく、親文字が漢字だけなら省ける)。`db/ruby.py` と同じ決め方で読む
const RUBY =
  /[｜|]([^｜|《》\n]+)《([^《》\n]+)》|([々〆ヶ\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]+)《([^《》\n]+)》/g;

export type RubyPart = { text: string; ruby: string | null };

/** 文を、ルビの付いた語とそうでない所に分ける。 */
export function rubyParts(text: string): RubyPart[] {
  const parts: RubyPart[] = [];
  let at = 0;
  for (const match of text.matchAll(RUBY)) {
    if (match.index > at) parts.push({ text: text.slice(at, match.index), ruby: null });
    parts.push({ text: match[1] ?? match[3], ruby: match[2] ?? match[4] });
    at = match.index + match[0].length;
  }
  if (at < text.length) parts.push({ text: text.slice(at), ruby: null });
  return parts;
}

/** ルビを除いた文。 */
export const withoutRuby = (text: string) => text.replace(RUBY, (_all, base, _ruby, kanji) => base ?? kanji);
