"use client";

import type { NewsPage } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, LINE, PROBLEM } from "@/components/domain/news/bits";
import { NewsRow } from "@/components/domain/news/news-row";
import { NOTHING_BOX, SECTION_TITLE } from "@/components/domain/site/plain-list";
import { LoadingBox } from "@/components/ui/loading-box";
import { orOffline } from "@/lib/connection";
import { dayInWords } from "@/lib/event-desk";
import { dayAndTime, timeInWords } from "@/lib/events/event-home";
import { byDay, withFirst } from "@/lib/events/news";
import { fetchNews, type NewsAsked } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const SELECT =
  "min-h-12 w-full min-w-0 rounded-[10px] border border-input bg-background px-3 text-base font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
type Choice = Required<Pick<NewsAsked, "kind" | "game">>;
const ALL: Choice = { kind: "", game: "" };

/** The news of an event: one story on top, then the others by day. `first` is null for a draft: only the browser may ask for it. */
export function NewsList({ slug, first }: { slug: string; first: NewsPage | null }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const [choice, setChoice] = React.useState(ALL);
  const [data, setData] = React.useState<NewsPage | null>(first);
  const [page, setPage] = React.useState(1);
  const [busy, setBusy] = React.useState(false);
  const [failed, setFailed] = React.useState(false);
  const latest = React.useRef(0);

  const load = React.useCallback(
    async (asked: Choice, number: number) => {
      const turn = ++latest.current;
      setBusy(true);
      setFailed(false);
      const res = await orOffline(fetchNews(slug, { ...asked, page: number }));
      if (turn !== latest.current) return; // Something else was chosen meanwhile.
      setBusy(false);
      if (!res.ok || !res.data) return setFailed(true);
      const got = res.data;
      setPage(number);
      setData((before) => {
        if (number === 1 || !before) return got;
        // News posted meanwhile moves the pages, so the same one can come twice.
        const known = new Set(before.posts.map((p) => p.id));
        return { ...got, pinned: before.pinned, posts: [...before.posts, ...got.posts.filter((p) => !known.has(p.id))] };
      });
    },
    [slug],
  );

  // The server's copy can be a little old: ask once more, so that the newest news is really there.
  React.useEffect(() => {
    void load(ALL, 1);
  }, [load]);

  const choose = (next: Partial<Choice>) => {
    const asked = { ...choice, ...next };
    setChoice(asked);
    void load(asked, 1);
  };

  const [top, ...others] = withFirst(data?.posts ?? [], data?.pinned);
  const chosen = Boolean(choice.kind || choice.game);
  const { kinds = [], games = [] } = data ?? {};
  const select = (key: keyof Choice, all: string, options: [string, string][]) =>
    (options.length > 1 || choice[key]) && (
      <select
        aria-label={all}
        value={choice[key]}
        onChange={(e) => choose({ [key]: e.target.value })}
        className={cn(SELECT, choice[key] && "border-primary text-primary")}
      >
        <option value="">{all}</option>
        {options.map(([value, name]) => (
          <option key={value} value={value}>
            {name}
          </option>
        ))}
      </select>
    );

  return (
    <div className="space-y-5">
      {(kinds.length > 1 || games.length > 1 || chosen) && (
        <div role="group" aria-label={t("filter.label")} className="flex gap-2 sm:max-w-xl">
          {select("game", t("filter.games"), games.map((g) => [g.slug, pickField(locale, g, "name")]))}
          {select("kind", t("filter.kinds"), kinds.map((k) => [k, t(`kind.${k}`)]))}
        </div>
      )}
      {failed && (chosen || page > 1 || !data) && (
        <p role="alert" className={PROBLEM}>
          {t("listFailed")}{" "}
          <button type="button" onClick={() => void load(choice, 1)} className="min-h-12 font-bold underline">
            {t("tryAgain")}
          </button>
        </p>
      )}
      {!data && !failed && <LoadingBox className="h-64 rounded-xl bg-secondary" />}
      {data && !top && <p className={NOTHING_BOX}>{t("nothing")}</p>}
      <div aria-busy={busy} className={cn("space-y-6 lg:grid lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:items-start lg:gap-10 lg:space-y-0", busy && "opacity-60")}>
        {top && <NewsRow key={top.id} large post={top} time={top.posted_at ? dayAndTime(locale, top.posted_at) : ""} />}
        <div className="space-y-6">
          {byDay(others).map(({ day, posts }) => (
            <section key={day}>
              <h2 className={cn(SECTION_TITLE, "border-b border-border pb-1.5")}>{day && dayInWords(locale, day)}</h2>
              <ul className="divide-y divide-border">
                {posts.map((post) => (
                  <li key={post.id} className="py-3.5">
                    <NewsRow post={post} time={post.posted_at ? timeInWords(locale, post.posted_at) : ""} />
                  </li>
                ))}
              </ul>
            </section>
          ))}
          {data?.more && (
            <button type="button" disabled={busy} onClick={() => void load(choice, page + 1)} className={cn(BUTTON, LINE, "w-full")}>
              {t("showMore")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
