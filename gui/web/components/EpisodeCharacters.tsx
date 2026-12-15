"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import CharacterSheetModal from "@/components/CharacterSheetModal";
import Modal from "@/components/Modal";
import NameId from "@/components/NameId";
import { getCharacterCandidates, type Option } from "@/lib/api";
import { ageAt } from "@/lib/stamp";
import { T } from "@/lib/text";

// 検索欄・開始の欄を打ち終えるのを待つ時間(ms)。打つたびに API を引かない
const SEARCH_DELAY = 250;

/** 選択肢の表示名に、分かれば歳を添える(`Option.born` と episode の `start` から計算)。 */
function labelWithAge(label: string, born: string | null | undefined, at: unknown): string {
  const age = ageAt(born ?? null, at);
  return age === null ? label : `${label}(${age})`;
}

type Props = {
  characterIds: number[];
  onChange: (ids: number[]) => void;
  episodeStart: unknown;
  episodeStoryId: unknown;
  /** ボタンの横に名前を並べるか。話のページでは下に関係ごと並べる(`EpisodeCharacterRelations`)ので出さない */
  summary?: boolean;
  /** 選ぶモーダルの見出し。出来事の当事者を選ぶときに替える */
  modalTitle?: string;
  /** 選ぶボタンを止める(保存しているあいだなど) */
  disabled?: boolean;
};

/** プロットの登場人物・名前だけ出る人物と、出来事の当事者(`event_character`)。ボタンで、押すとモーダルで追加削除する。
 * その場で API へは保存せず、ページの編集中の値(`value.character_ids`)を更新するだけ(Save でまとめて保存)。
 * 候補は `/api/character_candidates` が一回で返す。検索欄が空なら、章(`story_id`)のプロットのうち開始(`start`)までに始まるものに
 * 登場した人物だけを、登場の回数の多い順に並べる。検索語を入れたら、開始の時点で生きている人物から探す。選んだ人物はいつも出す。
 * 並んだ名前(`summary`)を押すと、その人物を開始の時点で見るモーダル(`CharacterSheetModal`)を開く。 */
export default function EpisodeCharacters({
  characterIds,
  onChange,
  episodeStart,
  episodeStoryId,
  summary = true,
  modalTitle = T.episodeCharacters.modalTitle,
  disabled,
}: Props) {
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState("");
  const [viewing, setViewing] = useState<number | null>(null);
  // 読んだ人物(名前・誕生)。検索で読んだ人物も残し、選んだあとも名前を出せるようにする
  const [known, setKnown] = useState<Map<number, Option>>(() => new Map());
  // 検索欄が空のときの並び(章の人物)と、検索の当たりの並び。読んでいるあいだは null
  const [chapterOrder, setChapterOrder] = useState<number[] | null>(null);
  const [searchOrder, setSearchOrder] = useState<number[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const storyId = typeof episodeStoryId === "number" ? episodeStoryId : null;
  const time = typeof episodeStart === "string" && episodeStart ? episodeStart : null;
  const q = filter.trim();
  const remember = (items: Option[]) =>
    setKnown((prev) => {
      const next = new Map(prev);
      for (const item of items) next.set(item.id, item);
      return next;
    });

  // 章の人物は、章・時刻が変わったときと、名前を知らない人物が選ばれたとき(行を読み直したなど)に読む。
  // 名前を知らないまま返らない人物(消した人物)で引き直し続けないよう、聞いた組は覚えておく
  const unknownKey = characterIds.filter((id) => !known.has(id)).join(",");
  const asked = useRef(new Set<string>());
  useEffect(() => {
    const scopeKey = `${storyId}|${time}`;
    const key = `${scopeKey}|${unknownKey}`;
    if (asked.current.has(key) || (unknownKey === "" && asked.current.has(`${scopeKey}|`))) return;
    let alive = true;
    // 開始の欄を打っているあいだは読まない(打ち終えてから一度だけ)
    const timer = setTimeout(() => {
      asked.current.add(key);
      asked.current.add(`${scopeKey}|`);
      getCharacterCandidates({ storyId, time, q: "", ids: characterIds })
        .then((result) => {
          if (!alive) return;
          remember(result.items);
          setChapterOrder(result.items.map((item) => item.id));
          setError(null);
        })
        .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    }, SEARCH_DELAY);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
    // characterIds は名前を知らない人物(unknownKey)が変わったときだけ読み直せばよい
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [storyId, time, unknownKey]);

  // 検索は、打ち終えてから読む
  useEffect(() => {
    setSearchOrder(null);
    if (!open || !q) return;
    let alive = true;
    const timer = setTimeout(() => {
      getCharacterCandidates({ storyId, time, q, ids: characterIds })
        .then((result) => {
          if (!alive) return;
          remember(result.items);
          setSearchOrder(result.items.map((item) => item.id));
          setError(null);
        })
        .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    }, SEARCH_DELAY);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
    // 選び替えるたびに検索し直さない(選んだ人物は下で足す)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, q, storyId, time]);

  const selected = characterIds.map((id) => known.get(id)).filter((o): o is Option => o != null);
  const order = q ? searchOrder : chapterOrder;
  // 読んだあとに選んだ人物も、外したあとの位置が動かないよう、並びの後ろに足す
  const shown = useMemo(
    () =>
      order === null
        ? null
        : [...order, ...characterIds.filter((id) => !order.includes(id))]
            .map((id) => known.get(id))
            .filter((o): o is Option => o != null),
    [order, characterIds, known],
  );
  const toggle = (id: number) => onChange(characterIds.includes(id) ? characterIds.filter((v) => v !== id) : [...characterIds, id]);

  return (
    <>
      <button type="button" onClick={() => setOpen(true)} disabled={disabled}>
        {T.episodeCharacters.button(characterIds.length)}
      </button>
      {summary && (
        <span className="episode-characters-summary">
          {selected.length > 0
            ? selected.map((o, i) => (
                <span key={o.id}>
                  {i > 0 && " / "}
                  <button type="button" className="character-open" onClick={() => setViewing(o.id)}>
                    <NameId name={labelWithAge(o.label, o.born, episodeStart)} id={o.id} />
                  </button>
                </span>
              ))
            : T.episodeCharacters.none}
        </span>
      )}
      {viewing !== null && <CharacterSheetModal characterId={viewing} time={episodeStart} onClose={() => setViewing(null)} />}
      {open && (
        <Modal
          title={modalTitle}
          onClose={() => setOpen(false)}
          wide
          actions={
            <>
              <span className="spacer" />
              <button type="button" className="primary" onClick={() => setOpen(false)}>
                {T.picker.done}
              </button>
            </>
          }
        >
          <input
            type="text"
            className="picker-filter"
            placeholder={T.episodeCharacters.search}
            value={filter}
            autoFocus
            onChange={(e) => setFilter(e.target.value)}
          />
          {error && <div className="status error">{error}</div>}
          {shown === null ? (
            <span className="hint">{T.loading}</span>
          ) : (
            <>
              <div className="picker-grid">
                {shown.map((o) => (
                  <label key={o.id} className={`picker-option ${characterIds.includes(o.id) ? "selected" : ""}`}>
                    <input type="checkbox" checked={characterIds.includes(o.id)} onChange={() => toggle(o.id)} />
                    <NameId name={labelWithAge(o.label, o.born, episodeStart)} id={o.id} />
                  </label>
                ))}
              </div>
              {shown.length === 0 && <span className="hint">{q ? T.noCandidates : T.episodeCharacters.noChapterCharacters}</span>}
            </>
          )}
        </Modal>
      )}
    </>
  );
}
