"use client";

import type { NewsPost } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { TextLink } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { dayAndTime } from "@/lib/events/event-home";
import { headline } from "@/lib/events/news";
import { fetchNews, newsPhotoPath } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const SHOWN = 3;

/**
 * The newest three on the first page. With `slug` they are of that event and are asked for again, so
 * that news which was taken down goes away. Without news the whole block is left out.
 */
export function HomeNews({
  slug,
  first,
  lead = false,
  live = false,
}: {
  slug?: string;
  first: NewsPost[];
  /** After the event: the newest one is large. */
  lead?: boolean;
  /** During the event: ask every minute. */
  live?: boolean;
}) {
  const t = useTranslations("news");
  const locale = useLocale();
  const { session } = useAuth();
  const [posts, setPosts] = React.useState(first);

  React.useEffect(() => {
    if (!slug) return;
    let active = true;
    const load = () => {
      if (document.visibilityState !== "visible") return;
      void orOffline(fetchNews(slug)).then((res) => {
        if (active && res.ok && res.data) setPosts(res.data.posts);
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
        {posts.slice(0, SHOWN).map((post, i) => {
          const large = lead && i === 0;
          // A visitor finds the way to a members' photo on the page of the news itself.
          const photo = post.photo === "EVERYONE" || (post.photo === "MEMBERS" && session.authenticated);
          return (
            <li key={post.id}>
              <Link
                href={`/events/${post.event_slug}/news/${post.id}`}
                className={cn(
                  "group flex min-h-14 gap-3 py-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  large ? "flex-col" : "items-center",
                )}
              >
                {photo && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={newsPhotoPath(post.id, true)}
                    alt=""
                    loading="lazy"
                    onError={(e) => (e.currentTarget.hidden = true)}
                    className={cn(
                      "rounded-lg bg-secondary object-cover",
                      large ? "aspect-[4/3] w-full sm:max-w-xl" : "h-24 w-26 shrink-0",
                    )}
                  />
                )}
                <span className="min-w-0 flex-1">
                  <span className="block">
                    <span className="font-bold text-primary">{pickField(locale, post, "game") || t(`kind.${post.kind}`)}</span>{" "}
                    {post.posted_at && <span className="text-muted-foreground">{dayAndTime(locale, post.posted_at)}</span>}
                  </span>
                  <span
                    className={cn(
                      "line-clamp-3 break-words font-heading font-bold group-hover:text-primary",
                      large ? "text-[22px] leading-7" : "text-[17px] leading-6",
                    )}
                  >
                    {headline(post, locale).title}
                  </span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      <TextLink href={`/events/${slug ?? posts[0].event_slug}/news`}>{t("moreNews")}</TextLink>
    </section>
  );
}
