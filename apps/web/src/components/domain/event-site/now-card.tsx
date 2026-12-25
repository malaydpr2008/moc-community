"use client";

import { useLocale, useTranslations } from "next-intl";
import type { LiveItem } from "@moc-community/api-client";

import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { chaseFrom } from "@/lib/events/live-score";
import { pickField } from "@/lib/pick";
import { rallyLiveFrom } from "@/lib/rally";
import { cn } from "@/lib/utils";

/** A dot and a word, so that nobody has to know the color. */
export function OnNow({ className }: { className?: string }) {
  const t = useTranslations("eventHome");
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap font-bold text-primary", className)}>
      <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-primary motion-safe:animate-pulse" />
      {t("onNow")}
    </span>
  );
}

/** One game or performance that is going on: who plays, and the score in big numbers. */
export function NowCard({ item, slug, className }: { item: LiveItem; slug: string; className?: string }) {
  const t = useTranslations("live");
  const tRally = useTranslations("rally");
  const tScore = useTranslations("liveScoreboard");
  const locale = useLocale();
  const rally = rallyLiveFrom(item.score_payload);
  const chase = chaseFrom(item.score_payload);
  const place = item.place;
  const href =
    item.kind === "match" ? `/events/${slug}/matches/${item.id}` : `/events/${slug}/activities/${item.module_slug}`;

  const side = (name: string, points: number | null, leads: boolean) => (
    <span className="flex items-baseline justify-between gap-3">
      <span className={cn("min-w-0 break-words text-lg leading-6", leads ? "font-bold" : "font-medium")}>
        {sideName(name, locale) || t("tbd")}
      </span>
      {points !== null && (
        <span className="font-heading text-[28px] font-extrabold leading-8 tabular-nums">{points}</span>
      )}
    </span>
  );

  return (
    <Link
      href={href}
      className={cn(
        "block space-y-2 rounded-xl border border-border bg-card px-4 py-3.5 hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        className,
      )}
    >
      <span className="flex items-center justify-between gap-3">
        <OnNow />
        {place && <span className="min-w-0 break-words text-right text-muted-foreground">{place}</span>}
      </span>
      <span className="block font-semibold">
        {pickField(locale, item, "module_name")}{" "}
        <span className="font-normal text-muted-foreground">{pickField(locale, item, "category_name")}</span>
      </span>
      {item.kind === "performance" ? item.performer_name && (
        <span className="block break-words text-lg font-bold">
          {item.performer_name}
          {item.title_or_topic && (
            <span className="block text-base font-normal text-muted-foreground">{item.title_or_topic}</span>
          )}
        </span>
      ) : (
        <>
          {side(item.side_a_name, rally ? rally.a : null, rally ? rally.a > rally.b : false)}
          {side(item.side_b_name, rally ? rally.b : null, rally ? rally.b > rally.a : false)}
        </>
      )}
      {rally ? (
        <span className="block text-muted-foreground">
          {tRally("setN", { n: rally.set })} · {tRally("setsWon", { a: rally.sets_won_a, b: rally.sets_won_b })}
        </span>
      ) : (
        item.kind === "match" &&
        (item.score_summary ? (
          <span className="block font-heading text-xl font-extrabold tabular-nums">{item.score_summary}</span>
        ) : (
          <span className="block text-muted-foreground">{t("noPoints")}</span>
        ))
      )}
      {chase && <span className="block font-semibold">{tScore("need", { runs: chase.need, balls: chase.balls })}</span>}
    </Link>
  );
}
