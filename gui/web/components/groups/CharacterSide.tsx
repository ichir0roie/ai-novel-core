"use client";

import type { MouseEvent } from "react";
import { CharacterSheetBody, characterSheetTitle, useCharacterSheet } from "@/components/CharacterSheetModal";
import { T } from "@/lib/text";

type Props = {
  characterId: number;
  // 章の期間の始め。この時点のパラメータ・年齢・居場所と、この時点までの来歴を出す
  at: string | null;
  // 「群れ(役)」の並び
  memberships: string[];
  // 章のプロットに出ない人物か
  absent: boolean;
  onOpen: (e: MouseEvent) => void;
  onClose: () => void;
};

/** 押した人物の基本の情報を横に出す。頭(名前・Open・×)は欄をスクロールしても上に残す */
export default function CharacterSide({ characterId, at, memberships, absent, onOpen, onClose }: Props) {
  const { sheet, error } = useCharacterSheet(characterId, at);
  return (
    <aside className="viz-side groups-side" aria-label={characterSheetTitle(sheet, characterId, at)}>
      <div className="groups-side-head">
        <div className="viz-head">
          <h2>{characterSheetTitle(sheet, characterId, at)}</h2>
          <button type="button" className="primary" onClick={onOpen}>
            {T.groups.open}
          </button>
          <button type="button" className="groups-side-close" onClick={onClose} aria-label={T.groups.close} title={T.groups.close}>
            ×
          </button>
        </div>
        {memberships.length > 0 && (
          <p className="groups-side-memberships">
            {T.groups.memberOf}: {memberships.join("、")}
          </p>
        )}
        {absent && <p className="groups-side-memberships hint">{T.groups.notInChapter}</p>}
      </div>
      {error && <div className="status error">{error}</div>}
      {!sheet ? !error && <div className="status info">{T.loading}</div> : <CharacterSheetBody sheet={sheet} at={at} side />}
    </aside>
  );
}
