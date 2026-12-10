"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import PageHelp from "@/components/PageHelp";
import CharacterSide from "@/components/groups/CharacterSide";
import GroupTree, { type Picked } from "@/components/groups/GroupTree";
import { getChapterGroups, type ChapterGroups } from "@/lib/api";
import { inChapter, layerGroups, membersByGroup } from "@/lib/groupTree";
import { PageTitle } from "@/lib/meta";
import { useOpenPage } from "@/lib/openPage";
import { useRefresh } from "@/lib/refresh";
import { selectedStoryId } from "@/lib/selectedStory";
import { T } from "@/lib/text";
import { useReplaceQuery } from "@/lib/timelinePage";

// 期間は日まで出せば足りる(時刻まで出すとツールバーが折り返す)
const day = (stamp: unknown) => (typeof stamp === "string" ? stamp.split(" ")[0] : stamp);

/** 章ごとの群れの木。左の段にツールバーと木、右半分に押した人物の欄をページの上から下まで出す。
 * 広い画面では右半分をいつも取っておき(何も押していなければ案内だけ)、開け閉めで木とツールバーを動かさない */
export default function GroupsPage() {
  const openPage = useOpenPage();
  const search = useSearchParams();
  const storyId = Number(search.get("story_id")) || null;
  const navigate = useReplaceQuery("/groups");
  const [data, setData] = useState<ChapterGroups | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [castOnly, setCastOnly] = useState(false);
  const [picked, setPicked] = useState<Picked | null>(null);

  // 章を付けずに開いたら、Menu の Story で選んでいる作品を開く
  useEffect(() => {
    const story = selectedStoryId();
    if (storyId === null && story !== null) navigate({ story_id: story });
  }, [storyId, navigate]);

  const load = useCallback(
    (id: number) =>
      getChapterGroups(id).then(
        (result) => (setData(result), setError(null)),
        (e) => setError(e instanceof Error ? e.message : String(e)),
      ),
    [],
  );

  useEffect(() => {
    if (storyId === null) return;
    setData(null);
    setPicked(null);
    void load(storyId);
  }, [storyId, load]);

  useRefresh(storyId === null ? null : () => load(storyId));

  const layers = useMemo(() => layerGroups(data?.groups ?? []), [data]);
  const members = useMemo(() => (data ? membersByGroup(data, castOnly) : new Map()), [data, castOnly]);
  const character = data && picked ? data.characters.find((c) => c.id === picked.characterId) : undefined;

  // 章に出る人だけに絞ったら、隠れた人の欄は閉じる
  useEffect(() => {
    if (castOnly && character && !inChapter(character)) setPicked(null);
  }, [castOnly, character]);

  // × で閉じたら、押した行へキーボードの位置を戻す
  const close = () => {
    const memberId = picked?.memberId;
    setPicked(null);
    requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-member-id="${memberId}"]`)?.focus());
  };

  const body = () => {
    if (storyId === null) return <div className="status info">{T.groups.pickStory}</div>;
    if (error) return <div className="status error">{error}</div>;
    if (!data) return <div className="status info">{T.loading}</div>;
    if (data.groups.length === 0) return <div className="status info">{T.groups.noGroups}</div>;
    return <GroupTree layers={layers} members={members} picked={picked} onPick={setPicked} onOpen={openPage} />;
  };

  return (
    <div className={`page-fill viz groups-page ${character ? "with-side" : ""}`}>
      <PageTitle kind={T.groups.title} record={data?.chapter.name} />
      <div className="groups-main">
        <div className="toolbar">
          <h1 style={{ margin: 0 }}>{T.groups.title}</h1>
          <PageHelp page={T.groups.title} help={T.help.groups} />
          {data && (
            <>
              <label className="hint">
                {T.groups.chapter}{" "}
                <select value={data.chapter.id} onChange={(e) => navigate({ story_id: Number(e.target.value) })}>
                  {data.chapters.map((c) => (
                    <option key={c.id} value={c.id}>
                      {T.nameId(c.name, c.id)}
                    </option>
                  ))}
                </select>
              </label>
              <span className="hint">
                {data.start == null && data.end == null ? T.groups.noPeriod : T.groups.period(T.span(day(data.start), day(data.end)))}
              </span>
              <label className="hint">
                <input type="checkbox" checked={castOnly} onChange={(e) => setCastOnly(e.target.checked)} /> {T.groups.castOnly}
              </label>
              <span className="hint">{T.groups.counts(data.groups.length, data.characters.length)}</span>
            </>
          )}
        </div>
        {body()}
      </div>
      {data && !character && (
        <aside className="viz-side groups-side groups-side-empty">
          <p className="hint">{T.groups.pickCharacter}</p>
        </aside>
      )}
      {data && character && (
        <CharacterSide
          key={character.id}
          characterId={character.id}
          at={data.start ?? null}
          memberships={data.groups.flatMap((g) =>
            g.members.filter((m) => m.character_id === character.id).map((m) => `${g.name}(${m.role ?? T.groups.noRole})`),
          )}
          absent={!inChapter(character)}
          onOpen={(e) => openPage(character.link, e)}
          onClose={close}
        />
      )}
    </div>
  );
}
