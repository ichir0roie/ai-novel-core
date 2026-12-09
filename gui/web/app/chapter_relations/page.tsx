"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import NameId from "@/components/NameId";
import PageHelp from "@/components/PageHelp";
import { getChapterRelations, type ChapterCharacter, type ChapterRelations } from "@/lib/api";
import { PageTitle } from "@/lib/meta";
import { useOpenPage } from "@/lib/openPage";
import { useRefresh } from "@/lib/refresh";
import { selectedStoryId } from "@/lib/selectedStory";
import { T } from "@/lib/text";
import { useReplaceQuery } from "@/lib/timelinePage";

type Member = { character: ChapterCharacter; role: string | null; relationId: number };

export default function ChapterRelationsPage() {
  const openPage = useOpenPage();
  const search = useSearchParams();
  const storyId = Number(search.get("story_id")) || null;
  const navigate = useReplaceQuery("/chapter_relations");
  const [data, setData] = useState<ChapterRelations | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [castOnly, setCastOnly] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);

  // 章を付けずに開いたら、Menu の Story で選んでいる作品を開く
  useEffect(() => {
    const picked = selectedStoryId();
    if (storyId === null && picked !== null) navigate({ story_id: picked });
  }, [storyId, navigate]);

  useEffect(() => {
    if (storyId === null) return;
    let alive = true;
    setData(null);
    setSelected(null);
    getChapterRelations(storyId)
      .then((result) => alive && (setData(result), setError(null)))
      .catch((e) => alive && setError(e instanceof Error ? e.message : String(e)));
    return () => {
      alive = false;
    };
  }, [storyId]);

  useRefresh(
    storyId === null
      ? null
      : () =>
          getChapterRelations(storyId)
            .then((result) => (setData(result), setError(null)))
            .catch((e) => setError(e instanceof Error ? e.message : String(e))),
  );

  const byId = useMemo(() => new Map((data?.characters ?? []).map((c) => [c.id, c])), [data]);
  const inChapter = (c: ChapterCharacter) => c.appears || c.mentioned;

  // 組織ごとの組員。章に出る人を先に、名前の順に並べる
  const groups = useMemo(() => {
    if (!data) return [];
    return data.groups.map((g) => ({
      group: byId.get(g.group_id)!,
      members: g.members
        .map((m): Member => ({ character: byId.get(m.character_id)!, role: m.role ?? null, relationId: m.relation_id }))
        .filter((m) => m.character && (!castOnly || inChapter(m.character)))
        .sort((a, b) => Number(inChapter(b.character)) - Number(inChapter(a.character)) || a.character.id - b.character.id),
    }));
  }, [data, byId, castOnly]);

  // どの組織にも属さない、章の人物
  const unaffiliated = useMemo(() => {
    if (!data) return [];
    const grouped = new Set([...data.groups.map((g) => g.group_id), ...data.groups.flatMap((g) => g.members.map((m) => m.character_id))]);
    return data.characters.filter((c) => inChapter(c) && !grouped.has(c.id));
  }, [data]);

  const related = useMemo(() => {
    if (!data || selected === null) return new Set<number>();
    return new Set(
      data.relations
        .filter((r) => r.character_1_id === selected || r.character_2_id === selected)
        .map((r) => (r.character_1_id === selected ? r.character_2_id : r.character_1_id)),
    );
  }, [data, selected]);

  const name = (id: number) => byId.get(id)?.name ?? T.idMark(id);

  const person = (c: ChapterCharacter, role: string | null, key: string | number) => (
    <li
      key={key}
      className={`cr-member ${inChapter(c) ? "" : "absent"} ${selected === c.id ? "selected" : ""} ${related.has(c.id) ? "related" : ""}`}
      onClick={() => setSelected((s) => (s === c.id ? null : c.id))}
      onDoubleClick={(e) => openPage(c.link, e)}
      title={inChapter(c) ? undefined : T.chapterRelations.notInChapter}
    >
      <span className="cr-role">{role ?? T.chapterRelations.noRole}</span>
      <span className="cr-name">
        <NameId name={c.name} id={c.id} />
        {c.kind !== "人物" && <span className="hint"> ({c.kind})</span>}
        {c.mentioned && <span className="hint"> · {T.chapterRelations.mentioned}</span>}
      </span>
    </li>
  );

  const side = () => {
    if (!data) return null;
    if (selected === null) return <p className="hint">{T.chapterRelations.pickCharacter}</p>;
    const c = byId.get(selected);
    if (!c) return null;
    const memberships = data.groups.flatMap((g) =>
      g.members.filter((m) => m.character_id === selected).map((m) => ({ group: g.group_id, role: m.role })),
    );
    const relations = data.relations.filter((r) => r.character_1_id === selected || r.character_2_id === selected);
    return (
      <>
        <div className="viz-head">
          <h2>{T.chapterRelations.relationsOf(c.name ?? T.idMark(c.id))}</h2>
          <button type="button" className="primary" onClick={(e) => openPage(c.link, e)}>
            {T.chapterRelations.open}
          </button>
        </div>
        {memberships.length > 0 && (
          <p>
            {T.chapterRelations.memberOf}:{" "}
            {memberships.map((m) => `${name(m.group)}(${m.role ?? T.chapterRelations.noRole})`).join("、")}
          </p>
        )}
        {relations.length === 0 ? (
          <p className="hint">{T.chapterRelations.noRelations}</p>
        ) : (
          <table className="cr-relations">
            <tbody>
              {relations.map((r) => (
                <tr key={r.id} className="row" onClick={(e) => openPage(`/tables/character_relation/${r.id}`, e)}>
                  <td>{T.relations.arrow(name(r.character_1_id), name(r.character_2_id), r.relation ?? null)}</td>
                  <td className="hint">{T.span(r.start, r.end)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </>
    );
  };

  const body = () => {
    if (storyId === null) return <div className="status info">{T.chapterRelations.pickStory}</div>;
    if (error) return <div className="status error">{error}</div>;
    if (!data) return <div className="status info">{T.loading}</div>;
    if (data.characters.length === 0) return <div className="status info">{T.chapterRelations.noCharacters}</div>;
    return (
      <div className="viz-body">
        <div className="cr-groups">
          {groups.map(({ group, members }) => (
            <section key={group.id} className="cr-group">
              <h2 onDoubleClick={(e) => openPage(group.link, e)} onClick={() => setSelected((s) => (s === group.id ? null : group.id))}>
                <NameId name={group.name} id={group.id} /> <span className="hint">({group.kind})</span>
              </h2>
              <ul>{members.map((m) => person(m.character, m.role, m.relationId))}</ul>
            </section>
          ))}
          {unaffiliated.length > 0 && (
            <section className="cr-group none">
              <h2>{T.chapterRelations.unaffiliated}</h2>
              <ul>{unaffiliated.map((c) => person(c, null, c.id))}</ul>
            </section>
          )}
        </div>
        <aside className="viz-side">{side()}</aside>
      </div>
    );
  };

  return (
    <div className="page-fill viz">
      <PageTitle kind={T.chapterRelations.title} record={data?.chapter.name} />
      <div className="toolbar">
        <h1 style={{ margin: 0 }}>{T.chapterRelations.title}</h1>
        <PageHelp page={T.chapterRelations.title} help={T.help.chapterRelations} />
        {data && (
          <>
            <label className="hint">
              {T.chapterRelations.chapter}{" "}
              <select value={data.chapter.id} onChange={(e) => navigate({ story_id: Number(e.target.value) })}>
                {data.chapters.map((c) => (
                  <option key={c.id} value={c.id}>
                    {T.nameId(c.name, c.id)}
                  </option>
                ))}
              </select>
            </label>
            <span className="hint">
              {data.start == null && data.end == null ? T.chapterRelations.noPeriod : T.chapterRelations.period(T.span(data.start, data.end))}
            </span>
            <label className="hint">
              <input type="checkbox" checked={castOnly} onChange={(e) => setCastOnly(e.target.checked)} /> {T.chapterRelations.castOnly}
            </label>
            <span className="hint">{T.chapterRelations.counts(data.groups.length, data.characters.length, data.relations.length)}</span>
          </>
        )}
      </div>
      {body()}
    </div>
  );
}
