"use client";

import { useEffect } from "react";
import type { TableMeta, TablesResponse } from "./api";
import tablesJson from "./tables.json";
import { T } from "./text";

// 表の列・子の一覧は API に聞かず、書き出した JSON(`gui/api/dump_static.py`)を画面に持つ
export const TABLES: TableMeta[] = (tablesJson as unknown as TablesResponse).tables;

// 一覧・足す画面から足せない表。話はいつもプロットから作る(プロットの画面・見取り図のプロットの枠の Create episode)
export const NOT_CREATABLE = new Set(["episode"]);

export function tableMeta(name: string): TableMeta | undefined {
  return TABLES.find((table) => table.name === name);
}

/** 表の欄と子の一覧が参照する表(選択欄が選択肢を読む先) */
export function referencedTables(meta: TableMeta): string[] {
  const columns = [...meta.columns, ...meta.child_lists.flatMap((child) => child.columns)];
  return [...new Set(columns.flatMap((column) => (column.references ? [column.references] : [])))];
}

// タブのタイトルを「ページの種類 - レコードの名前」に合わせる(record が無ければ種類だけ)。
// Next の metadata(layout.tsx の静的 <title>)がハイドレート後に遅れて自分の値で <title> を
// 上書きしてくることがあるため、一度書き換えたあとも MutationObserver で見張り、書き戻す
export function PageTitle({ kind, record }: { kind: string | null | undefined; record?: string | null }) {
  useEffect(() => {
    if (!kind) return;
    const desired = T.pageTitle(kind, record);
    document.title = desired;
    const observer = new MutationObserver(() => {
      if (document.title !== desired) document.title = desired;
    });
    observer.observe(document.head, { childList: true, subtree: true, characterData: true });
    return () => observer.disconnect();
  }, [kind, record]);
  return null;
}
