import { Calendar, MapPin, Medal, Trophy } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { CategoryWinners, FestivalList, GameRanking } from "@moc-community/api-client";

import { Link } from "@/i18n/routing";
import { cn } from "@/lib/utils";
import { eventState, formatDateRange } from "@/lib/events/dates";
import { pickField } from "@/lib/pick";
import { mediaPath } from "@/lib/site/shared";

/** "Starts in 3 days", "Live now · day 1 of 2", "Finished" (spec 015 US1). */
export function EventStateBadge({
  festival,
  className,
}: {
  festival: Pick<FestivalList, "start_date" | "end_date">;
  className?: string;
}) {
  const t = useTranslations("site.state");
  const state = eventState(festival.start_date, festival.end_date);
  const styles: Record<string, string> = {
    live: "bg-red-600 text-white",
    startsIn:
      "bg-orange-100 text-orange-800 dark:bg-orange-950/60 dark:text-orange-200",
    finished: "bg-secondary text-secondary-foreground",
    undated: "bg-secondary text-secondary-foreground",
  };
  let text: string;
  switch (state.kind) {
    case "live":
      text = state.of > 1 ? t("liveDay", { day: state.day, of: state.of }) : t("live");
      break;
    case "startsIn":
      text = t("startsIn", { days: state.days });
      break;
    case "finished":
      text = t("finished");
      break;
    default:
      text = t("undated");
  }
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-bold",
        styles[state.kind],
        className,
      )}
    >
      {state.kind === "live" && (
        <span aria-hidden="true" className="h-2 w-2 animate-pulse rounded-full bg-white" />
      )}
      {text}
    </span>
  );
}

export function EventMeta({
  festival,
  className,
}: {
  festival: Pick<FestivalList, "start_date" | "end_date" | "venue" | "venue_hi">;
  className?: string;
}) {
  const locale = useLocale();
  const dates = formatDateRange(locale, festival.start_date, festival.end_date);
  const venue = pickField(locale, festival, "venue");
  if (!dates && !venue) return null;
  return (
    <div className={cn("flex flex-wrap gap-x-4 gap-y-1 text-sm", className)}>
      {dates && (
        <span className="inline-flex items-center gap-1.5">
          <Calendar className="h-4 w-4" />
          {dates}
        </span>
      )}
      {venue && (
        <span className="inline-flex items-center gap-1.5">
          <MapPin className="h-4 w-4" />
          {venue}
        </span>
      )}
    </div>
  );
}

export function EventCard({ festival, liveCount }: { festival: FestivalList; liveCount?: number }) {
  const locale = useLocale();
  const tLive = useTranslations("site.eventsIndex");
  const cover = mediaPath(festival.cover_url);
  return (
    <Link
      href={`/events/${festival.slug}`}
      className="group flex h-full flex-col overflow-hidden rounded-xl border border-border bg-card shadow-xs transition-colors hover:border-orange-300 dark:hover:border-orange-800"
    >
      {cover ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={cover} alt="" loading="lazy" className="aspect-[16/7] w-full object-cover" />
      ) : (
        <div
          aria-hidden="true"
          className="flex aspect-[16/7] w-full items-center justify-center bg-gradient-to-br from-orange-100 to-amber-50 dark:from-orange-950/50 dark:to-stone-900"
        >
          <Trophy className="h-8 w-8 text-orange-400" />
        </div>
      )}
      <div className="flex flex-1 flex-col gap-2 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <EventStateBadge festival={festival} className="w-fit" />
          {festival.event_type ? (
            // Spec 011 Part C: the kind of event, from the library.
            <span className="rounded-full bg-secondary px-2 py-0.5 text-xs font-semibold text-secondary-foreground">
              {festival.event_type.icon ? `${festival.event_type.icon} ` : ""}
              {pickField(locale, festival.event_type, "name")}
            </span>
          ) : null}
          {liveCount ? (
            <span className="rounded-full bg-red-50 px-2 py-0.5 text-xs font-bold text-red-700 dark:bg-red-950/60 dark:text-red-300">
              {tLive("liveCount", { count: liveCount })}
            </span>
          ) : null}
        </div>
        <h3 className="font-heading text-base font-bold leading-snug group-hover:text-primary">
          {pickField(locale, festival, "title")}
        </h3>
        <EventMeta festival={festival} className="text-xs text-muted-foreground" />
      </div>
    </Link>
  );
}

const MEDAL = ["", "text-amber-500", "text-stone-400", "text-orange-700"];

export function WinnersGrid({
  winners,
  showEvent = false,
}: {
  winners: CategoryWinners[];
  showEvent?: boolean;
}) {
  const t = useTranslations("site.winners");
  const locale = useLocale();
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {winners.map((w) => (
        <div key={w.category_id} className="rounded-xl border border-border bg-card p-4 shadow-xs">
          <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {pickField(locale, w, "module_name")}
            {showEvent ? ` · ${pickField(locale, w, "festival_title")}` : ""}
          </p>
          <Link
            href={`/events/${w.festival_slug}/activities/${w.module_slug}`}
            className="font-heading text-base font-bold hover:text-primary"
          >
            {pickField(locale, w, "category_name")}
          </Link>
          <ol className="mt-3 space-y-2">
            {w.places.map((p) => {
              const avatar = mediaPath(p.avatar_url);
              return (
                <li key={`${p.rank}-${p.registration_id}`} className="flex items-center gap-3">
                  <Medal className={cn("h-5 w-5 shrink-0", MEDAL[p.rank])} aria-hidden="true" />
                  <span className="sr-only">{t("place", { rank: p.rank })}</span>
                  {avatar ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={avatar} alt="" loading="lazy" className="h-8 w-8 rounded-full object-cover" />
                  ) : (
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-secondary text-xs font-bold">
                      {Array.from(p.name)[0]?.toUpperCase()}
                    </span>
                  )}
                  <span className={cn("text-sm", p.rank === 1 ? "font-bold" : "font-medium")}>
                    {p.name}
                  </span>
                </li>
              );
            })}
          </ol>
        </div>
      ))}
    </div>
  );
}

export function RankingsMini({ games }: { games: GameRanking[] }) {
  const t = useTranslations("site.stats");
  const locale = useLocale();
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {games.map((g) => (
        <Link
          key={g.module_slug}
          href={`/stats/${g.module_slug}`}
          className="rounded-xl border border-border bg-card p-4 shadow-xs hover:border-orange-300"
        >
          <p className="font-heading text-base font-bold">{pickField(locale, g, "module_name")}</p>
          <ol className="mt-2 space-y-1.5">
            {g.rows.map((r) => (
              <li key={r.registration_id} className="flex items-center justify-between gap-2 text-sm">
                <span className="truncate">
                  <span className="mr-2 font-mono text-xs text-muted-foreground">{r.position}.</span>
                  {r.display_name}
                </span>
                <span className="shrink-0 font-mono text-xs tabular-nums text-muted-foreground">
                  {t("pointsShort", { points: r.points })}
                </span>
              </li>
            ))}
          </ol>
        </Link>
      ))}
    </div>
  );
}

export function SectionTitle({
  children,
  action,
}: {
  children: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
      <h2 className="font-heading text-lg font-bold tracking-tight">{children}</h2>
      {action}
    </div>
  );
}
