"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { getTableCounts } from "@/lib/api";
import { HIDDEN_TABLES } from "@/lib/hidden";
import { PageTitle, TABLES } from "@/lib/meta";
import { useRefresh } from "@/lib/refresh";
import { useSelectedStoryId } from "@/lib/selectedStory";
import PageHelp from "@/components/PageHelp";
import { T } from "@/lib/text";

export default function Home() {
  const [counts, setCounts] = useState<Record<string, number> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const storyId = useSelectedStoryId();
  // 画面の札。Overview は Menu で選んだ作品があれば、その作品の見取り図へ直に飛ぶ
  const views = [
    { href: storyId === null ? "/overview" : `/overview?story_id=${storyId}`, label: T.nav.overview, sub: T.home.view.overview },
    { href: "/event_timeline", label: T.nav.eventTimeline, sub: T.home.view.eventTimeline },
    { href: "/maps", label: T.nav.maps, sub: T.home.view.maps },
    { href: "/relations", label: T.nav.relations, sub: T.home.view.relations },
    { href: "/chapter_relations", label: T.nav.chapterRelations, sub: T.home.view.chapterRelations },
    { href: "/expansions", label: T.nav.expansions, sub: T.home.view.expansions },
    { href: "/interface", label: T.nav.endpoints, sub: T.home.view.endpoints },
  ];

  const load = useCallback(
    () =>
      getTableCounts()
        .then((result) => {
          setCounts(result.counts);
          setError(null);
        })
        .catch((e) => setError(e instanceof Error ? e.message : String(e))),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);
  useRefresh(load);

  return (
    <>
      <PageTitle kind={T.home.title} />
      <div className="page-heading">
        <h1>{T.home.title}</h1>
        <PageHelp page={T.home.title} help={T.help.home} />
      </div>
      {error && <div className="status error">{error}</div>}
      <h2 className="home-section">{T.home.views}</h2>
      <div className="cards">
        {views.map((view) => (
          <Link key={view.href} href={view.href} className="card view-card">
            <div className="view-title">{view.label}</div>
            <div className="sub">{view.sub}</div>
          </Link>
        ))}
      </div>
      <h2 className="home-section">{T.home.tables}</h2>
      <div className="cards">
        {TABLES.filter((table) => !HIDDEN_TABLES.has(table.name)).map((table) => (
          <Link key={table.name} href={`/tables/${table.name}`} className="card">
            <div className="sub">
              <code>{table.name}</code>
            </div>
            <div className="count">{counts?.[table.name] ?? "…"}</div>
          </Link>
        ))}
      </div>
    </>
  );
}
