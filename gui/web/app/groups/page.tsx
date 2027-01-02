"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import PageHelp from "@/components/PageHelp";
import ReferenceSelect from "@/components/ReferenceSelect";
import CharacterSide from "@/components/groups/CharacterSide";
import GroupSide from "@/components/groups/GroupSide";
import GroupTree, { type Picked } from "@/components/groups/GroupTree";
import { getChapterGroups, type ChapterGroups } from "@/lib/api";
import { buildForest, inChapter, membersByGroup } from "@/lib/groupTree";
import { PageTitle } from "@/lib/meta";
import { useOpenPage } from "@/lib/openPage";
import { useLatest } from "@/lib/latest";
import { useRefresh } from "@/lib/refresh";
import { shareChapter, useDefaultChapter } from "@/lib/chapter";
import { T } from "@/lib/text";
import { useReplaceQuery } from "@/lib/timelinePage";

// 期間は日まで出せば足りる(時刻まで出すとツールバーが折り返す)
const day = (stamp: unknown) => (typeof stamp === "string" ? stamp.split(" ")[0] : stamp);

/** 章ごとの群れの木。左の段にツールバーと木、人物を押したときだけ右半分にその人物の欄をページの上から下まで出す */
export default function GroupsPage() {
  const openPage = useOpenPage();
  const search = useSearchParams();
  const storyId = Number(search.get("story_id")) || null;
  const navigate = useReplaceQuery("/groups");
  const [data, setData] = useState<ChapterGroups | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [castOnly, setCastOnly] = useState(false);
  const [showRelated, setShowRelated] = useState(true);
  const [picked, setPicked] = useState<Picked | null>(null);
  // 人物の欄と群れの欄は、どちらか一つだけを出す
  // 群れは URL(`?group=`)に持ち、プロットを開いて戻っても欄を開いたままにする
  const pickedGroupId = Number(search.get("group")) || null;
  const pickCharacter = (next: Picked | null) => (setPicked(next), next && pickedGroupId !== null && navigate({ group: null }));
  const pickGroup = (next: number | null) => (navigate({ group: next }), next !== null && setPicked(null));
  // × か Escape で閉じたら、押した札の名前へキーボードの位置を戻す
  const closeGroup = useCallback(() => {
    const groupId = pickedGroupId;
    navigate({ group: null });
    requestAnimationFrame(() => document.querySelector<HTMLElement>(`[data-group-id="${groupId}"]`)?.focus());
  }, [navigate, pickedGroupId]);

  useDefaultChapter(
    storyId,
    useCallback((id: number) => navigate({ story_id: id }), [navigate]),
    { required: true },
  );

  const startLoad = useLatest();
  const load = useCallback(
    (id: number) => {
      const isLatest = startLoad();
      return getChapterGroups(id).then(
        (result) => isLatest() && (setData(result), setError(null)),
        (e) => isLatest() && setError(e instanceof Error ? e.message : String(e)),
      );
    },
    [startLoad],
  );

  useEffect(() => {
    setData(null);
    setPicked(null);
    if (storyId === null) return;
    void load(storyId);
  }, [storyId, load]);

  useRefresh(storyId === null ? null : () => load(storyId));

  const groups = useMemo(() => (data?.groups ?? []).filter((g) => showRelated || !g.related), [data, showRelated]);
  const forest = useMemo(() => buildForest(groups), [groups]);
  const members = useMemo(() => (data ? membersByGroup(data, castOnly) : new Map()), [data, castOnly]);
  const character = data && picked ? data.characters.find((c) => c.id === picked.characterId) : undefined;
  // 欄を開いて左の段が狭くなると省くので、全体を title に添える
  const period = data ? (data.start == null && data.end == null ? T.groups.noPeriod : T.groups.period(T.span(day(data.start), day(data.end)))) : undefined;
  const counts = data ? T.groups.counts(groups.length, data.characters.length) : undefined;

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
    return (
      <GroupTree
        forest={forest}
        members={members}
        picked={picked}
        onPick={pickCharacter}
        pickedGroupId={pickedGroupId}
        onPickGroup={pickGroup}
      />
    );
  };

  return (
    <div className={`page-fill viz groups-page ${character || pickedGroupId !== null ? "with-side" : ""}`}>
      <PageTitle kind={T.groups.title} record={data?.chapter.name} />
      <div className="groups-main">
        <div className="toolbar">
          <h1 style={{ margin: 0 }}>{T.groups.title}</h1>
          <PageHelp page={T.groups.title} help={T.help.groups} />
          <div className="hint timeline-filter">
            {T.groups.chapter}
            <ReferenceSelect
              table="story"
              value={storyId}
              nullable={false}
              onChange={(value) => {
                shareChapter(value);
                navigate({ story_id: value, group: null });
              }}
              title={T.groups.chapter}
            />
          </div>
          {data && (
            <>
              <span className="hint groups-shrink" title={period}>
                {period}
              </span>
              <label className="hint">
                <input type="checkbox" checked={castOnly} onChange={(e) => setCastOnly(e.target.checked)} /> {T.groups.castOnly}
              </label>
              <label className="hint">
                <input type="checkbox" checked={showRelated} onChange={(e) => setShowRelated(e.target.checked)} /> {T.groups.showRelated}
              </label>
              <span className="hint groups-shrink" title={counts}>
                {counts}
              </span>
            </>
          )}
        </div>
        {body()}
      </div>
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
      {data && pickedGroupId !== null && (
        <GroupSide key={pickedGroupId} groupId={pickedGroupId} onOpen={openPage} onClose={closeGroup} />
      )}
    </div>
  );
}
