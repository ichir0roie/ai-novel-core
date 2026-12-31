"use client";

import { useCallback, useEffect, useState } from "react";
import { getTableCounts } from "@/lib/api";
import { PageTitle } from "@/lib/meta";
import { useRefresh } from "@/lib/refresh";
import PageHelp from "@/components/PageHelp";
import PageSections from "@/components/PageSections";
import { T } from "@/lib/text";

export default function Home() {
  const [counts, setCounts] = useState<Record<string, number> | null>(null);
  const [error, setError] = useState<string | null>(null);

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
      <div className="panel">
        <PageSections counts={counts} />
      </div>
    </>
  );
}
