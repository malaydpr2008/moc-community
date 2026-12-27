"use client";

import type { NewsDesk as Desk, NewsDeskPost } from "@moc-community/api-client";
import { ArrowLeft, Plus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { AlertsCard } from "@/components/domain/live/my-event";
import { BUTTON, DARK, PROBLEM, troubleOf, useSignedIn, type Trouble } from "@/components/domain/news/bits";
import { DeskStory } from "@/components/domain/news/desk-story";
import { WaitingNewsList } from "@/components/domain/news/waiting-news-list";
import { TextLink } from "@/components/domain/site/plain-list";
import { useSync } from "@/components/domain/sync-provider";
import { LoadingBox } from "@/components/ui/loading-box";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchNewsDesk } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const TITLE = "font-heading text-xl font-bold";

/** Spec 013: news to look at, what is posted, and for a writer what became of their own news. */
export function NewsDesk({ slug }: { slug: string }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const signedIn = useSignedIn(`/work/events/${slug}/news`);
  const { newsItems } = useSync();
  const [data, setData] = React.useState<Desk | null>(null);
  const [trouble, setTrouble] = React.useState<Trouble | null>(null);
  const onPhone = newsItems.length;

  const load = React.useCallback(async () => {
    const res = await orOffline(fetchNewsDesk(slug));
    if (res.ok && res.data) setData(res.data);
    setTrouble(res.ok ? null : troubleOf(res.status));
  }, [slug]);

  React.useEffect(() => {
    if (!signedIn) return;
    void load();
    const again = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", again);
    return () => document.removeEventListener("visibilitychange", again);
    // `onPhone`: news that has just left the phone is now in the list.
  }, [signedIn, load, onPhone]);

  if (!signedIn) return null;

  const posts = data?.posts ?? [];
  const waiting = posts.filter((p) => p.state === "WAITING");
  const others = posts.filter((p) => p.state !== "WAITING");
  const onRow = (row: NewsDeskPost) => setData((now) => now && { ...now, posts: now.posts.map((p) => (p.id === row.id ? row : p)) });
  const story = (post: NewsDeskPost) => (
    <DeskStory key={post.id} slug={slug} post={post} decides={Boolean(data?.can_post)} onDesk={setData} onRow={onRow} onStale={() => void load()} />
  );

  return (
    <div className="mx-auto max-w-xl space-y-6 pb-10">
      <header>
        <Link
          href="/work"
          className="desk-back inline-flex min-h-12 items-center gap-2 text-base font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
          {t("workspace")}
        </Link>
        <h1 className="font-heading text-2xl font-bold">{t("title")}</h1>
        {data && <p className="text-muted-foreground">{pickField(locale, data, "event_title")}</p>}
      </header>

      {trouble !== "denied" && (
        <Link href={`/work/events/${slug}/news/new`} className={cn(BUTTON, DARK, "w-full")}>
          <Plus className="h-5 w-5" aria-hidden="true" />
          {t("write")}
        </Link>
      )}
      {trouble && (
        <p role="alert" className={PROBLEM}>
          {t(`trouble.${trouble}`)}
        </p>
      )}
      {!data && !trouble && <LoadingBox className="h-64 rounded-xl bg-secondary" />}

      {onPhone > 0 && (
        <section className="space-y-3">
          <h2 className={TITLE}>{t("onPhoneTitle")}</h2>
          <WaitingNewsList />
        </section>
      )}

      {data && (
        <>
          {(waiting.length > 0 || data.can_post) && (
            <section className="space-y-3">
              <h2 className={TITLE}>{t(data.can_post ? "toLookAt" : "yoursWait", { count: waiting.length })}</h2>
              {waiting.length ? <ul className="space-y-3">{waiting.map(story)}</ul> : <p className="rounded-xl bg-secondary p-4">{t("nothingWaits")}</p>}
            </section>
          )}
          {data.can_post && <AlertsCard slug={slug} purpose={t("alerts")} />}
          {others.length > 0 && (
            <section className="space-y-3">
              <h2 className={TITLE}>{t(data.can_post ? "earlier" : "yours")}</h2>
              <ul className="space-y-3">{others.map(story)}</ul>
            </section>
          )}
          {data.can_change_lines && <TextLink href="/work/news-lines">{t("lines.title")}</TextLink>}
        </>
      )}
    </div>
  );
}
