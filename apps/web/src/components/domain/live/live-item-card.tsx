"use client";

import { Clock, MapPin, Mic2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { LiveItem } from "@moc-community/api-client";

import { Link } from "@/i18n/routing";
import { clockTime, itemState, type ItemState } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { mediaPath } from "@/lib/site/shared";
import { cn } from "@/lib/utils";
import { sideName } from "@/lib/draw";
import { FollowStar } from "./follow-star";
import type { Follows } from "./use-follows";

const BADGE: Record<ItemState, string> = {
  live: "bg-red-600 text-white",
  waiting: "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200",
  upcoming: "bg-secondary text-secondary-foreground",
  delayed: "bg-amber-500 text-white",
  finished: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200",
  cancelled: "bg-stone-200 text-stone-700 line-through dark:bg-stone-800 dark:text-stone-300",
};

export function StateBadge({ state, className }: { state: ItemState; className?: string }) {
  const t = useTranslations("live.state");
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-bold uppercase tracking-wide",
        BADGE[state],
        className,
      )}
    >
      {state === "live" && <span aria-hidden="true" className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" />}
      {t(state)}
    </span>
  );
}

function Avatar({ url, name }: { url: string | null | undefined; name: string }) {
  const src = mediaPath(url);
  if (src) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={src} alt="" loading="lazy" className="h-8 w-8 shrink-0 rounded-full object-cover" />;
  }
  return (
    <span
      aria-hidden="true"
      className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-secondary text-xs font-bold"
    >
      {Array.from(name || "?")[0]?.toUpperCase()}
    </span>
  );
}

/** One match or performance on the hub: who, what, where, the score in its own form. */
export function LiveItemCard({
  item,
  slug,
  large = false,
  follows,
}: {
  item: LiveItem;
  slug: string;
  large?: boolean;
  follows?: Follows;
}) {
  const t = useTranslations("live");
  const locale = useLocale();
  const state = itemState(item);
  const activity = [pickField(locale, item, "module_name"), pickField(locale, item, "category_name")]
    .filter(Boolean)
    .join(" · ");
  const finished = state === "finished";

  const side = (which: "a" | "b") => {
    const name = sideName(which === "a" ? item.side_a_name : item.side_b_name, locale) || t("tbd");
    const avatar = which === "a" ? item.side_a_avatar_url : item.side_b_avatar_url;
    const won = finished && item.winner_side === (which === "a" ? "A" : "B");
    return (
      <div className={cn("flex min-w-0 items-center gap-2", finished && !won && !item.is_draw && "opacity-60")}>
        <Avatar url={avatar} name={name} />
        <span className={cn("truncate", large ? "text-lg" : "text-sm", won ? "font-extrabold" : "font-semibold")}>
          {name}
        </span>
        {won && <span className="sr-only">{t("winner")}</span>}
        {follows && (
          <FollowStar follows={follows} id={which === "a" ? item.side_a_registration_id : item.side_b_registration_id} name={name} />
        )}
      </div>
    );
  };

  return (
    <div
      className={cn(
        "relative rounded-xl border bg-card p-4 shadow-xs transition-colors hover:border-orange-300 dark:hover:border-orange-800",
        state === "live" ? "border-red-300 dark:border-red-900" : "border-border",
      )}
    >
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <Link
          href={`/events/${slug}/activities/${item.module_slug}`}
          className="min-w-0 truncate text-xs font-semibold uppercase tracking-wide text-muted-foreground after:absolute after:inset-0 after:rounded-xl after:content-['']"
        >
          {activity}
          {item.round_label ? ` · ${pickField(locale, item, "round_label")}` : ""}
        </Link>
        <StateBadge state={state} />
      </div>

      {item.kind === "performance" ? (
        <div className="flex items-center gap-3">
          <Avatar url={item.side_a_avatar_url} name={item.performer_name} />
          <div className="min-w-0">
            <p className="flex items-center gap-1">
              <span className={cn("truncate font-bold", large ? "text-lg" : "text-sm")}>{item.performer_name}</span>
              {follows && <FollowStar follows={follows} id={item.side_a_registration_id} name={item.performer_name} />}
            </p>
            {item.title_or_topic && (
              <p className="truncate text-xs text-muted-foreground">{item.title_or_topic}</p>
            )}
          </div>
          <span className="ml-auto inline-flex items-center gap-1 text-xs text-muted-foreground">
            <Mic2 className="h-3.5 w-3.5" />#{item.order_number ?? "–"}
          </span>
        </div>
      ) : (
        <div className="flex items-center gap-3">
          <div className="min-w-0 flex-1 space-y-2">
            {side("a")}
            {side("b")}
          </div>
          {item.score_summary && (
            <p
              className={cn(
                "shrink-0 text-right font-mono font-bold tabular-nums",
                large ? "text-2xl" : "text-base",
                state === "live" && "text-red-600 dark:text-red-400",
              )}
            >
              {item.score_summary}
            </p>
          )}
        </div>
      )}

      {(item.place || item.scheduled_at || state === "waiting") && (
        <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
          {item.place && (
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3.5 w-3.5" />
              {item.place}
            </span>
          )}
          {item.scheduled_at && !finished && (
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" />
              {clockTime(locale, item.scheduled_at)}
            </span>
          )}
          {state === "waiting" && <span className="font-semibold text-amber-700">{t("waitingForScorer")}</span>}
        </div>
      )}
    </div>
  );
}
