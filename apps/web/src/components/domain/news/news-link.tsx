"use client";

import { Newspaper } from "lucide-react";
import { useTranslations } from "next-intl";
import * as React from "react";

import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchNewsDesk } from "@/lib/events/news-api";
import { getMeta } from "@/lib/offline/sync-client";

/** For everybody who may send news of this event: the way to it, with the number that waits. */
export function NewsLink({ slug }: { slug: string }) {
  const t = useTranslations("news");
  const [waiting, setWaiting] = React.useState<number | null>(null);

  React.useEffect(() => {
    let active = true;
    void orOffline(fetchNewsDesk(slug)).then(async (res) => {
      // Without internet: whoever could write before still can.
      const count =
        res.ok && res.data
          ? res.data.can_post
            ? res.data.waiting
            : 0
          : res.status === 0 && (await getMeta<unknown>(`news_write:${slug}`, null))
            ? 0
            : null;
      if (active) setWaiting(count);
    });
    return () => {
      active = false;
    };
  }, [slug]);

  if (waiting === null) return null;
  return (
    <Link
      href={`/work/events/${slug}/news`}
      className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
    >
      <Newspaper className="h-5 w-5 shrink-0" aria-hidden="true" />
      {t("title")}
      {waiting > 0 && (
        <span className="ml-auto rounded-full bg-primary px-2.5 py-0.5 text-base font-bold text-primary-foreground">
          {t("waitingShort", { count: waiting })}
        </span>
      )}
    </Link>
  );
}
