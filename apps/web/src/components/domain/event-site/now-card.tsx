"use client";

import { useLocale, useTranslations } from "next-intl";
import type { LiveItem } from "@moc-community/api-client";

import { ScoreBoard } from "@/components/domain/score-board";
import { Link } from "@/i18n/routing";
import { sideIn } from "@/lib/draw";
import { chaseFrom } from "@/lib/events/live-score";
import { pickField } from "@/lib/pick";
import { scoreView } from "@/lib/score-view";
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
  const tScore = useTranslations("liveScoreboard");
  const locale = useLocale();
  const score = scoreView(item.score_payload);
  const chase = chaseFrom(item.score_payload);
  const place = item.place;
  const href =
    item.kind === "match" ? `/events/${slug}/matches/${item.id}` : `/events/${slug}/activities/${item.module_slug}`;

  const names = [sideIn(locale, item, "a") || t("tbd"), sideIn(locale, item, "b") || t("tbd")] as const;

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
          {pickField(locale, item, "performer_name")}
          {item.title_or_topic && (
            <span className="block text-base font-normal text-muted-foreground">{item.title_or_topic}</span>
          )}
        </span>
      ) : (
        <>
          {score ? (
            <ScoreBoard score={score} names={names} />
          ) : (
            names.map((name, i) => (
              <span key={i} className="block min-w-0 break-words text-lg font-medium leading-6">
                {name}
              </span>
            ))
          )}
          {/* A game without points, such as a win or a draw, has only words. */}
          {!score && <span className="block text-muted-foreground">{(item.template_type !== "SETS_POINTS" && item.score_summary) || t("noPoints")}</span>}
        </>
      )}
      {chase && <span className="block font-semibold">{tScore("need", { runs: chase.need, balls: chase.balls })}</span>}
    </Link>
  );
}
