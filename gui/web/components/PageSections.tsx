import Link from "next/link";
import { Fragment } from "react";
import { PAGE_SECTIONS, type PageLink } from "@/lib/pages";

type Props = {
  /** 今の画面のパス。渡せば、その行き先に印を付ける */
  pathname?: string;
  /** 表ごとの行の数。渡せば行の右端に出し、画面の説明も添える(読めるまでは null) */
  counts?: Record<string, number> | null;
};

function PageTree({ pages, pathname, counts }: Props & { pages: PageLink[] }) {
  return (
    <ul className="tree page-tree">
      {pages.map((page) => {
        const current = pathname === page.href || pathname?.startsWith(`${page.href}/`);
        return (
          <li key={page.href}>
            <Link href={page.href} className={current ? "active" : ""} aria-current={current ? "page" : undefined}>
              <span className="page-label">
                {/* 狭い幅で表の名前を折るときは、_ の後ろで折る */}
                {page.label.split(/(?<=_)/).map((part, i) => (
                  <Fragment key={i}>
                    {i > 0 && <wbr />}
                    {part}
                  </Fragment>
                ))}
              </span>
              {counts !== undefined && page.table && <span className="page-count">{counts?.[page.table]?.toLocaleString("en-US") ?? "…"}</span>}
              {counts !== undefined && page.sub && <span className="page-sub">{page.sub}</span>}
            </Link>
            {page.children && page.children.length > 0 && <PageTree pages={page.children} pathname={pathname} counts={counts} />}
          </li>
        );
      })}
    </ul>
  );
}

/** 行き先を、作品・人物・群れなどの分類ごとに、親の表の下に子の表を置いた木で並べる。メニューとトップで使う。 */
export default function PageSections({ pathname, counts }: Props) {
  return (
    <div className="page-sections">
      {PAGE_SECTIONS.map((section) => (
        <section key={section.title}>
          <h2>{section.title}</h2>
          <PageTree pages={section.pages} pathname={pathname} counts={counts} />
        </section>
      ))}
    </div>
  );
}
