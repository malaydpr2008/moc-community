"use client";

import type { NewsPost } from "@moc-community/api-client";
import { ChevronRight } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { BUTTON, LINE, NewsPhoto, PROBLEM } from "@/components/domain/news/bits";
import { ShareButton } from "@/components/domain/ShareButton";
import { NOTHING_BOX, PAGE_TITLE } from "@/components/domain/site/plain-list";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { dayAndTime } from "@/lib/events/event-home";
import { headline } from "@/lib/events/news";
import { fetchNewsPost } from "@/lib/events/news-api";
import { pickField } from "@/lib/pick";
import { LoadingBox } from "@/components/ui/loading-box";
import { cn } from "@/lib/utils";

/** One piece of news, as it opens from a WhatsApp message. */
export function NewsRead({ slug, id, first }: { slug: string; id: string; first: NewsPost | null }) {
  const t = useTranslations("news");
  const locale = useLocale();
  const [post, setPost] = React.useState(first);
  const [state, setState] = React.useState<"loading" | "gone" | "failed" | "here">(first ? "here" : "loading");

  // The server's copy can be a little old: news that was taken down goes away here at once.
  React.useEffect(() => {
    let active = true;
    void orOffline(fetchNewsPost(id)).then((res) => {
      if (!active) return;
      if (res.ok && res.data) {
        setPost(res.data);
        setState("here");
      } else if (res.status === 404) setState("gone");
      else setState((now) => (now === "here" ? now : "failed"));
    });
    return () => {
      active = false;
    };
  }, [id]);

  const more = (
    <Link href={`/events/${slug}/news`} className={cn(BUTTON, LINE, "w-full")}>
      {t("moreNews")}
    </Link>
  );
  const page = "mx-auto max-w-2xl space-y-5";

  if (state === "loading") return <LoadingBox className={cn(page, "h-96 rounded-xl bg-secondary")} />;
  if (state !== "here" || !post) {
    return (
      <div className={page}>
        {state === "gone" ? <h1 className={NOTHING_BOX}>{t("gone")}</h1> : <p className={PROBLEM}>{t("listFailed")}</p>}
        {more}
      </div>
    );
  }

  const { title, small } = headline(post, locale);
  const path = `/events/${slug}/news/${id}`;
  return (
    <article className={page}>
      <NewsPhoto
        id={id}
        who={post.photo}
        next={path}
        className="-mx-4 -mt-5 max-h-[70vh] min-h-48 w-[calc(100%+2rem)] max-w-none object-contain sm:mx-0 sm:mt-0 sm:w-full sm:rounded-xl"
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
      {more}
    </article>
  );
}
