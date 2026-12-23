"use client";

import type { NewsPage } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, LINE, NewsPhoto, PROBLEM } from "@/components/domain/news/bits";
import { NOTHING_BOX } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { dayAndTime } from "@/lib/events/event-home";
import { headline } from "@/lib/events/news";
import { fetchNews } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";
import { LoadingBox } from "@/components/ui/loading-box";

const FILTERS = [
  { kind: "", label: "all" },
  { kind: "WINNER", label: "winners" },
  { kind: "NOTICE", label: "notices" },
] as const;
type Filter = (typeof FILTERS)[number]["kind"];

/** The news of an event, newest first. `first` is null for a draft: only the browser may ask for it. */
export function NewsList({ slug, first }: { slug: string; first: NewsPage | null }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const [kind, setKind] = React.useState<Filter>("");
  const [data, setData] = React.useState<NewsPage | null>(first);
  const [page, setPage] = React.useState(1);
  const [busy, setBusy] = React.useState(false);
  const [failed, setFailed] = React.useState(false);
  const latest = React.useRef(0);

  const load = React.useCallback(
    async (nextKind: Filter, nextPage: number) => {
      const turn = ++latest.current;
      setBusy(true);
      setFailed(false);
      const res = await orOffline(fetchNews(slug, nextPage, nextKind));
      if (turn !== latest.current) return; // Another button was tapped meanwhile.
      setBusy(false);
      if (!res.ok || !res.data) return setFailed(true);
      const got = res.data;
      setKind(nextKind);
      setPage(nextPage);
      setData((before) => {
        if (nextPage === 1 || !before) return got;
        // News posted meanwhile moves the pages, so the same one can come twice.
        const known = new Set(before.posts.map((p) => p.id));
        return { ...got, posts: [...before.posts, ...got.posts.filter((p) => !known.has(p.id))] };
      });
    },
    [slug],
  );

  // The server's copy can be a little old: ask once more, so that the newest news is really there.
  React.useEffect(() => {
    void load("", 1);
  }, [load]);

  const posts = data?.posts ?? [];
  return (
    <div className="space-y-5">
      {(posts.length > 0 || kind !== "") && (
        <div role="group" aria-label={t("filter.label")} className="flex flex-wrap gap-2">
          {FILTERS.map((f) => (
            <button
              key={f.label}
              type="button"
              aria-pressed={f.kind === kind}
              onClick={() => void load(f.kind, 1)}
              className={cn(
                BUTTON,
                "min-h-12 text-base",
                f.kind === kind ? "border-2 border-primary bg-accent text-accent-foreground" : LINE,
              )}
            >
              {t(`filter.${f.label}`)}
            </button>
          ))}
        </div>
      )}
      {failed && !(data && page === 1 && kind === "") && (
        <p role="alert" className={PROBLEM}>
          {t("listFailed")}{" "}
          <button type="button" onClick={() => void load(kind, 1)} className="min-h-12 font-bold underline">
            {t("tryAgain")}
          </button>
        </p>
      )}
      {!data && !failed && <LoadingBox className="h-64 rounded-xl bg-secondary" />}
      {data && posts.length === 0 && <p className={NOTHING_BOX}>{t("nothing")}</p>}
      <ul className="divide-y divide-border sm:grid sm:grid-cols-2 sm:gap-x-8 sm:divide-y-0">
        {posts.map((post, i) => {
          const { title, small } = headline(post, locale);
          return (
            <li key={post.id} className={cn("space-y-2 py-4", i === 0 && "pt-0 sm:pt-4")}>
              <Link
                href={`/events/${slug}/news/${post.id}`}
                className="group block space-y-2 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <NewsPhoto id={post.id} who={post.photo} small className="aspect-[4/3] w-full rounded-lg object-cover" />
                <p>
                  <span className="font-bold text-primary">{pickField(locale, post, "game") || t(`kind.${post.kind}`)}</span>{" "}
                  {post.posted_at && <span className="text-muted-foreground">{dayAndTime(locale, post.posted_at)}</span>}
                </p>
                {small && <p className="break-words font-semibold text-muted-foreground">{small}</p>}
                <h2 className="break-words font-heading text-xl font-bold leading-7 group-hover:text-primary">{title}</h2>
                {post.body && <p className="line-clamp-3 break-words text-muted-foreground">{post.body}</p>}
              </Link>
            </li>
          );
        })}
      </ul>
      {data?.more && (
        <button type="button" disabled={busy} onClick={() => void load(kind, page + 1)} className={cn(BUTTON, LINE, "w-full")}>
          {t("showMore")}
        </button>
      )}
    </div>
  );
}
