import { TABLES } from "./meta";
import { T } from "./text";

/** メニューとトップに並べる行き先。`table` は行の数を出す表、`children` はその表の行に属する表 */
export type PageLink = { href: string; label: string; sub?: string; table?: string; children?: PageLink[] };
export type PageSection = { title: string; pages: PageLink[] };

// メニューとトップに出さない表。話は作品の中から、人物相関は人物の中から見る
const HIDDEN_TABLES = new Set(["episode", "character_relation"]);

const table = (name: string, ...children: PageLink[]): PageLink => ({ href: `/tables/${name}`, label: name, table: name, children });

const SECTIONS: PageSection[] = [
  {
    title: T.nav.section.stories,
    pages: [
      { href: "/overview", label: T.nav.overview, sub: T.home.view.overview },
      table("story", table("plot"), table("foreshadowing")),
      table("event"),
      { href: "/checks", label: T.nav.checks, sub: T.home.view.checks },
    ],
  },
  {
    title: T.nav.section.characters,
    pages: [
      { href: "/relations", label: T.nav.relations, sub: T.home.view.relations },
      table("character", table("character_skill"), table("character_motivation")),
    ],
  },
  {
    title: T.nav.section.groups,
    pages: [
      { href: "/groups", label: T.nav.groups, sub: T.home.view.groups },
      table("social_group", table("social_group_member"), table("social_group_norm"), table("social_group_tie"), table("social_group_view")),
    ],
  },
  {
    title: T.nav.section.world,
    pages: [
      { href: "/maps", label: T.nav.maps, sub: T.home.view.maps },
      table("location"),
      table("idea"),
      table("custom_stamp"),
    ],
  },
  { title: T.nav.section.writing, pages: [table("style_preference"), table("meme"), table("oracle")] },
  { title: T.nav.section.tools, pages: [{ href: "/interface", label: T.nav.endpoints, sub: T.home.view.endpoints }] },
];

const flatten = (pages: PageLink[]): PageLink[] => pages.flatMap((page) => [page, ...flatten(page.children ?? [])]);

const placed = new Set(flatten(SECTIONS.flatMap((section) => section.pages)).map((page) => page.table));
// 表を足したときに、上の並びへ書き忘れても行き先が消えないようにする
const rest = TABLES.filter((t) => !placed.has(t.name) && !HIDDEN_TABLES.has(t.name)).map((t) => table(t.name));

export const PAGE_SECTIONS: PageSection[] = rest.length > 0 ? [...SECTIONS, { title: T.nav.section.other, pages: rest }] : SECTIONS;
export const ALL_PAGES: PageLink[] = flatten(PAGE_SECTIONS.flatMap((section) => section.pages));
