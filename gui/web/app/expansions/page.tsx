"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { deleteDay, listExpansions, readExpansion, type Expansion, type ExpansionDetail } from "@/lib/api";
import { TABLES, PageTitle } from "@/lib/meta";
import PageHelp from "@/components/PageHelp";
import { useRefresh } from "@/lib/refresh";
import { T } from "@/lib/text";

// 行のページを持つ表(来歴・知る相手などの子の行は、表と id だけを出す)
const PAGED_TABLES = new Set(TABLES.map((table) => table.name));

function RowRef({ table, id }: { table: string; id: number }) {
  return PAGED_TABLES.has(table) ? <Link href={`/tables/${table}/${id}`}>{`${table} #${id}`}</Link> : <span>{`${table} #${id}`}</span>;
}

function Detail({ expansion, onDeleted }: { expansion: ExpansionDetail; onDeleted: () => void }) {
  const [error, setError] = useState<string | null>(null);
  const remove = async () => {
    if (!window.confirm(T.expansions.confirmDeleteDay(expansion.id))) return;
    setError(null);
    try {
      await deleteDay(expansion.id);
      onDeleted();
    } catch (e) {
      setError(T.expansions.actionFailed(e instanceof Error ? e.message : String(e)));
    }
  };

  return (
    <div className="expansion-detail panel">
      <h2>
        #{expansion.id} {T.expansions.mode[expansion.mode] ?? expansion.mode}{" "}
        <span className={`status-tag ${expansion.status}`}>{T.expansions.status[expansion.status] ?? expansion.status}</span>
      </h2>
      <div className="hint">
        {expansion.time && <span>{T.expansions.time}: {expansion.time} </span>}
        {expansion.actor_id !== null && <span>{T.expansions.actor}: <RowRef table="character" id={expansion.actor_id} /></span>}
      </div>
      <h3>{T.expansions.prompt}</h3>
      <pre>{expansion.prompt}</pre>
      {expansion.summary && (
        <>
          <h3>{T.expansions.summary}</h3>
          <pre>{expansion.summary}</pre>
        </>
      )}
      <h3>{T.expansions.events}</h3>
      {expansion.events.length === 0 ? (
        <div className="hint">{T.expansions.noEvents}</div>
      ) : (
        <table className="list">
          <tbody>
            {expansion.events.map((event) => (
              <tr key={event.id}>
                <td>{event.time}</td>
                <td><Link href={`/tables/event/${event.id}`}>{event.name}</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {expansion.mode === "character" && (
        <div>
          <button type="button" className="danger" title={T.expansions.deleteDayHint} onClick={remove}>{T.expansions.deleteDay}</button>
        </div>
      )}
      {error && <div className="status error">{error}</div>}
    </div>
  );
}

/** 世界の展開(作者モード・人物モード)の一覧と、一つの展開で足した出来事。 */
export default function ExpansionsPage() {
  const [mode, setMode] = useState("");
  const [items, setItems] = useState<Expansion[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<ExpansionDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    listExpansions({ limit: 200, ...(mode ? { mode } : {}) })
      .then((rows) => {
        setItems(rows);
        setError(null);
      })
      .catch((e) => setError(T.expansions.loadFailed(e instanceof Error ? e.message : String(e))));
  }, [mode, reload]);

  useEffect(() => {
    if (selected === null) {
      setDetail(null);
      return;
    }
    readExpansion(selected).then(setDetail).catch((e) => setError(T.expansions.loadFailed(String(e))));
  }, [selected, reload]);

  const refresh = useCallback(() => setReload((n) => n + 1), []);
  useRefresh(refresh);

  return (
    <>
      <PageTitle kind={T.expansions.title} />
      <div className="page-heading">
        <h1>{T.expansions.title}</h1>
        <PageHelp page={T.expansions.title} help={T.help.expansions} />
      </div>
      <div className="hint">{T.expansions.intro}</div>
      <div className="toolbar">
        <span className="segment">
          {["", "author", "character"].map((value) => (
            <button key={value} type="button" className={mode === value ? "on" : ""} onClick={() => setMode(value)}>
              {value ? T.expansions.mode[value] : T.expansions.filterAll}
            </button>
          ))}
        </span>
      </div>
      {error && <div className="status error">{error}</div>}
      <div className="expansions">
        <div className="expansions-list">
          {items?.length === 0 && <div className="hint">{T.expansions.empty}</div>}
          <table className="list">
            <tbody>
              {items?.map((item) => (
                <tr key={item.id} className={item.id === selected ? "selected" : ""} onClick={() => setSelected(item.id)}>
                  <td>{item.id}</td>
                  <td>{T.expansions.mode[item.mode] ?? item.mode}</td>
                  <td className="prompt">{item.prompt || item.summary}</td>
                  <td><span className={`status-tag ${item.status}`}>{T.expansions.status[item.status] ?? item.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {detail && <Detail expansion={detail} onDeleted={() => { setSelected(null); refresh(); }} />}
      </div>
    </>
  );
}
