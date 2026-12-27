"use client";

import type { NewsRead as Story } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { useAuth } from "@/components/domain/auth-provider";
import { EventGoesOn, useBelow } from "@/components/domain/coverage/event-goes-on";
import { NotHere, useFresh } from "@/components/domain/fresh";
import { BUTTON, LINE, NewsPhoto } from "@/components/domain/news/bits";
import { StoryFacts, WhenAndWhere } from "@/components/domain/news/story-facts";
import { ShareButton } from "@/components/domain/ShareButton";
import { PAGE_TITLE, TextLink } from "@/components/domain/site/plain-list";
import { useSite } from "@/components/domain/site-provider";
import { ChannelLine } from "@/components/domain/site/whatsapp";
import { Link } from "@/i18n/routing";
import type { BelowAnswer, EventBelow } from "@/lib/events/event-below";
import { dayAndTime } from "@/lib/events/event-home";
import { headline, tagOf, updatedAt, withoutWinners } from "@/lib/events/news";
import { fetchNewsPost } from "@/lib/events/news-api";
import { choosesPhotos } from "@/lib/leads";
import { pickField } from "@/lib/pick";
import { siteName } from "@/lib/site/shared";
import { cn } from "@/lib/utils";

/** From edge to edge on a phone. */
const LARGE = "-mx-4 max-h-[70vh] w-[calc(100%+2rem)] max-w-none object-contain sm:mx-0 sm:w-full sm:rounded-xl";
const AGAIN_MS = 60_000;

/** As in a newspaper: what it is about, the headline, who writes and when, the photo, the text, and the facts. */
function StoryOnTop({ slug, post, writes }: { slug: string; post: Story; writes: boolean }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const { site } = useSite();
  const { title, small } = headline(post, locale);
  const { day } = post.facts;
  const body = pickField(locale, post, "body");
  const text = day ? withoutWinners(body, day.winners) : body;
  const updated = updatedAt(post);
  const path = `/events/${slug}/news/${post.id}`;
  return (
    <article className="space-y-5">
      <header className="space-y-2.5">
        <p className="font-bold text-primary">{tagOf(post, locale, (kind) => t(`kind.${kind}`))}</p>
        <h1 className={cn(PAGE_TITLE, "break-words")}>{title}</h1>
        {small && <p className="break-words text-[18px] leading-7">{small}</p>}
        <p className="text-muted-foreground">
          {t("by", { site: siteName(site, locale) })}
          <br />
          {[post.posted_at && dayAndTime(locale, post.posted_at), updated && t("updated", { time: dayAndTime(locale, updated) })].filter(Boolean).join(" · ")}
        </p>
        <WhenAndWhere at={post.begins_at} place={pickField(locale, post, "place")} />
      </header>
      <NewsPhoto post={post} next={path} className={LARGE} />
      {text && <p className="whitespace-pre-line break-words text-[17px] leading-7">{text}</p>}
      <StoryFacts slug={slug} post={post} />
      {post.photos.map((photo) => (
        <NewsPhoto key={photo.id} post={post} more={photo} className={LARGE} />
      ))}
      <ShareButton look="invite" className="w-full" title={title} text={small} path={path} />
      {writes && <TextLink href={`/work/events/${slug}/news`}>{t("changeStory")}</TextLink>}
    </article>
  );
}

/** One piece of news, as it opens from a WhatsApp message, and below it the event goes on. */
export function NewsRead({ slug, id, first, below: answer }: { slug: string; id: string; first: Story | null; below: BelowAnswer }) {
  const t = useTranslations("news");
  const { session } = useAuth();
  const ask = React.useCallback(() => fetchNewsPost(id), [id]);
  const { data: post, state, load } = useFresh(ask, first, AGAIN_MS);
  const below: EventBelow | null = useBelow(slug, answer);
  const top = React.useMemo(() => new Set([`news-${id}`]), [id]);
  return (
    <EventGoesOn slug={slug} below={below} page={`news-${id}`} top={top}>
      <div className="space-y-5">
        {post && state === "here" ? (
          <StoryOnTop slug={slug} post={post} writes={session.authenticated && choosesPhotos(session, post.event_id)} />
        ) : (
          <NotHere state={state} gone={t("gone")} again={() => void load()} />
        )}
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
