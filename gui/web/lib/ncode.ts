/** なろうの小説の番号(`story.narou_novel_id`)から N コードを組む。下 4 桁は 1〜9999 で回り、英字は a を 0 とする 26 進 */
export function ncodeOf(novelNumber: number): string {
  const digits = ((novelNumber - 1) % 9999) + 1;
  let rest = (novelNumber - digits) / 9999;
  let letters = "";
  do {
    letters = String.fromCharCode(97 + (rest % 26)) + letters;
    rest = Math.floor(rest / 26);
  } while (rest > 0);
  return `n${String(digits).padStart(4, "0")}${letters}`;
}
