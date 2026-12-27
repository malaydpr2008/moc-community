"use client";

import type { NewsPost } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { NewsRow } from "@/components/domain/news/news-row";
import { TextLink } from "@/components/domain/site/plain-list";
import { orOffline } from "@/lib/connection";
import { dayAndTime } from "@/lib/events/event-home";
import { withFirst } from "@/lib/events/news";
import { fetchNews } from "@/lib/events/news-api";

const SHOWN = 3;

/**
 * The first three on the first page: the one that a site admin keeps on top, then the newest. With `slug` they are of
 * that event and are asked for again, so that news which was taken down goes away. Without news the whole block is left out.
 */
export function HomeNews({
  slug,
  first,
  lead = false,
  live = false,
}: {
  slug?: string;
  first: NewsPost[];
  /** After the event: the first one is large. */
  lead?: boolean;
  /** During the event: ask every minute. */
  live?: boolean;
}) {
  const t = useTranslations("news");
  const locale = useLocale();
  const [posts, setPosts] = React.useState(first);

  React.useEffect(() => {
    if (!slug) return;
    let active = true;
    const load = () => {
      if (document.visibilityState !== "visible") return;
      void orOffline(fetchNews(slug)).then((res) => {
        if (active && res.ok && res.data) setPosts(withFirst(res.data.posts, res.data.pinned));
      });
    };
    load();
    const timer = live ? setInterval(load, 60_000) : null;
    document.addEventListener("visibilitychange", load);
    return () => {
      active = false;
      if (timer) clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
    };
  }, [slug, live]);

  if (posts.length === 0) return null;
  return (
    <section className="space-y-1">
      <h2 className="font-heading text-[19px] font-bold leading-7 lg:text-2xl">{t("title")}</h2>
      <ul className="divide-y divide-border">
        {posts.slice(0, SHOWN).map((post, i) => (
          <li key={post.id} className="py-3.5">
            <NewsRow post={post} large={lead && i === 0} time={post.posted_at ? dayAndTime(locale, post.posted_at) : ""} />
          </li>
        ))}
      </ul>
      <TextLink href={`/events/${slug ?? posts[0].event_slug}/news`}>{t("moreNews")}</TextLink>
    </section>
  );
}
