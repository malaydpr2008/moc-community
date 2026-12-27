"use client";

import type { NewsPost } from "@moc-community/api-client";
import { ChevronRight } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { EventGoesOn, useBelow } from "@/components/domain/coverage/event-goes-on";
import { NotHere, useFresh } from "@/components/domain/fresh";
import { BUTTON, LINE, NewsPhoto } from "@/components/domain/news/bits";
import { ShareButton } from "@/components/domain/ShareButton";
import { PAGE_TITLE } from "@/components/domain/site/plain-list";
import { ChannelLine } from "@/components/domain/site/whatsapp";
import { Link } from "@/i18n/routing";
import type { BelowAnswer } from "@/lib/events/event-below";
import { dayAndTime } from "@/lib/events/event-home";
import { headline } from "@/lib/events/news";
import { fetchNewsPost } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

function Post({ slug, post }: { slug: string; post: NewsPost }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const { title, small } = headline(post, locale);
  const path = `/events/${slug}/news/${post.id}`;
  return (
    <article className="space-y-5">
      <NewsPhoto
        id={post.id}
        who={post.photo}
        ratio={post.photo_ratio}
        next={path}
        className="-mx-4 -mt-5 max-h-[70vh] w-[calc(100%+2rem)] max-w-none object-contain sm:mx-0 sm:mt-0 sm:w-full sm:rounded-xl"
      />
      <header className="space-y-1.5">
        <p>
          <span className="font-bold text-primary">{pickField(locale, post, "game") || t(`kind.${post.kind}`)}</span>{" "}
          {post.posted_at && <span className="text-muted-foreground">{dayAndTime(locale, post.posted_at)}</span>}
        </p>
        {small && <p className="break-words text-[17px] font-semibold text-muted-foreground">{small}</p>}
        <h1 className={cn(PAGE_TITLE, "break-words")}>{title}</h1>
      </header>
      {post.body && <p className="whitespace-pre-line break-words text-[17px] leading-7">{post.body}</p>}
      {post.match_id && (
        <Link
          href={`/events/${slug}/matches/${post.match_id}`}
          className="flex min-h-14 items-center justify-between gap-3 rounded-xl border border-border p-3.5 text-[17px] font-semibold hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {t("seeMatch")}
          <ChevronRight className="h-5 w-5 shrink-0 text-muted-foreground" aria-hidden="true" />
        </Link>
      )}
      <ShareButton look="invite" className="w-full" title={title} text={small} path={path} />
    </article>
  );
}

/** One piece of news, as it opens from a WhatsApp message, and below it the event goes on. */
export function NewsRead({ slug, id, first, below: answer }: { slug: string; id: string; first: NewsPost | null; below: BelowAnswer }) {
  const t = useTranslations("news");
  const ask = React.useCallback(() => fetchNewsPost(id), [id]);
  const { data: post, state, load } = useFresh(ask, first);
  const below = useBelow(slug, answer);
  const top = React.useMemo(() => new Set([`news-${id}`]), [id]);
  return (
    <EventGoesOn slug={slug} below={below} page={`news-${id}`} top={top}>
      <div className="space-y-5">
        {post && state === "here" ? <Post slug={slug} post={post} /> : <NotHere state={state} gone={t("gone")} again={() => void load()} />}
        {!below && (
          <>
            <ChannelLine text="news" />
            <Link href={`/events/${slug}/news`} className={cn(BUTTON, LINE, "w-full")}>
              {t("moreNews")}
            </Link>
          </>
        )}
      </div>
    </EventGoesOn>
  );
}
