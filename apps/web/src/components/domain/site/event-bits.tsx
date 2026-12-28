import { Calendar, MapPin, Medal } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { CategoryWinners, FestivalList } from "@moc-community/api-client";

import { PlainRow } from "@/components/domain/site/plain-list";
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
    live: "bg-primary text-primary-foreground",
    startsIn: "bg-accent text-accent-foreground",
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
        "inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-base font-bold",
        styles[state.kind],
        className,
      )}
    >
      {state.kind === "live" && (
        <span aria-hidden="true" className="h-2 w-2 rounded-full bg-primary-foreground" />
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
    <div className={cn("flex flex-wrap gap-x-4 gap-y-1 text-base", className)}>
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

/** One event in a list: name, dates, place, and what is on now. */
export function EventRow({ festival, liveCount }: { festival: FestivalList; liveCount?: number }) {
  const locale = useLocale();
  const tLive = useTranslations("site.eventsIndex");
  const state = eventState(festival.start_date, festival.end_date).kind;
  const line = [
    formatDateRange(locale, festival.start_date, festival.end_date),
    pickField(locale, festival, "venue"),
  ].filter(Boolean);
  return (
    <PlainRow href={`/events/${festival.slug}`} title={pickField(locale, festival, "title")}>
      {line.length > 0 && <span className="block">{line.join(", ")}</span>}
      {(state === "live" || state === "startsIn" || Boolean(liveCount)) && (
        <span className="mt-1 flex flex-wrap items-center gap-2">
          {state !== "undated" && state !== "finished" && <EventStateBadge festival={festival} />}
          {liveCount ? (
            <span className="font-semibold text-foreground">{tLive("liveCount", { count: liveCount })}</span>
          ) : null}
        </span>
      )}
    </PlainRow>
  );
}

const MEDAL = ["", "text-amber-500", "text-stone-400", "text-amber-800 dark:text-amber-700"];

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
    <div className="grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-3">
      {winners.map((w) => (
        <div key={w.category_id} className="border-t border-border pt-3">
          <p className="text-muted-foreground">
            {pickField(locale, w, "module_name")}
            {showEvent ? `, ${pickField(locale, w, "festival_title")}` : ""}
          </p>
          <Link
            href={`/events/${w.festival_slug}/activities/${w.module_slug}`}
            className="inline-flex min-h-12 items-center font-heading text-[19px] font-bold hover:text-primary"
          >
            {pickField(locale, w, "category_name")}
          </Link>
          <ol className="space-y-2">
            {w.places.map((p) => {
              const avatar = mediaPath(p.avatar_url);
              const name = pickField(locale, p, "name");
              return (
                <li key={`${p.rank}-${p.registration_id}`} className="flex items-center gap-3">
                  <Medal className={cn("h-5 w-5 shrink-0", MEDAL[p.rank])} aria-hidden="true" />
                  <span className="sr-only">{t("place", { rank: p.rank })}</span>
                  {avatar ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={avatar} alt="" loading="lazy" className="h-8 w-8 rounded-full object-cover" />
                  ) : (
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-secondary text-base font-bold">
                      {Array.from(name)[0]?.toUpperCase()}
                    </span>
                  )}
                  <span className={cn("text-base", p.rank === 1 ? "font-bold" : "")}>{name}</span>
                </li>
              );
            })}
          </ol>
        </div>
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
      <h2 className="font-heading text-[19px] font-bold lg:text-[22px]">{children}</h2>
      {action}
    </div>
  );
}
