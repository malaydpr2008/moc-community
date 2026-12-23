"use client";

import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { MatchBell, type useMatchAlerts } from "@/components/domain/live/match-bell";
import { Link } from "@/i18n/routing";
import { timeInWords } from "@/lib/events/event-home";
import type { MatchRow } from "@/lib/events/find-match";
import { dayLabel } from "@/lib/live";

/** "21-15" must not break between its two numbers. */
const together = (score: string) => score.replace(/(\d)\s?[-–]\s?(\d)/g, "$1\u2060–\u2060$2");

/** One match, race or performance of the schedule: when, who, what, where and how it ended (spec 057). */
export const Row = React.memo(function Row({
  row,
  slug,
  today,
  alerts,
}: {
  row: MatchRow;
  slug: string;
  today: string;
  alerts: ReturnType<typeof useMatchAlerts>;
}) {
  const t = useTranslations("findMatch");
  const locale = useLocale();
  const upcoming = row.state === "upcoming";
  const nobody = row.names.every((n) => !n);
  const names = row.kind === "match" && !nobody ? row.names.map((n) => n || t("notKnown")) : row.names.filter(Boolean);
  const what = [row.game, row.group, row.round].filter(Boolean);
  // Without names the game itself is the headline.
  const title = names.length ? names : what.splice(0, 1);
  const result = [row.winner && t("won", { name: row.winner }), together(row.score)].filter(Boolean).join(", ");
  const href =
    row.kind === "match" ? `/events/${slug}/matches/${row.id}` : row.gameSlug ? `/events/${slug}/activities/${row.gameSlug}` : "";
  const body = (
    <>
      <span className="leading-[21px]">
        {row.day && row.day !== today && <span className="block text-base text-muted-foreground">{dayLabel(locale, row.day)}</span>}
        {row.time && upcoming && <span className="block text-base text-muted-foreground">{t("about")}</span>}
        {row.time ? (
          <strong className="block text-[17px] tabular-nums">{timeInWords(locale, row.time)}</strong>
        ) : (
          upcoming && <span className="block text-muted-foreground">{t("noTime")}</span>
        )}
      </span>
      <span className="min-w-0 break-words">
        {row.soon && <span className="block font-bold text-primary">{t("soon")}</span>}
        {title.map((name, i) => (
          <strong key={i} className="block text-[17px] leading-6 group-hover:text-primary">
            {name}
          </strong>
        ))}
        {row.kind === "match" && nobody && <span className="block">{t("sidesNotKnown")}</span>}
        {what.length > 0 && <span className="block text-muted-foreground">{what.join(", ")}</span>}
        {row.place && <span className="block text-muted-foreground">{row.place}</span>}
        {result && <span className="block font-bold text-emerald-800 dark:text-emerald-300">{result}</span>}
      </span>
    </>
  );
  const shape = "group grid min-h-12 min-w-0 flex-1 grid-cols-[5.25rem_minmax(0,1fr)] gap-2.5 rounded-md lg:grid-cols-[8rem_minmax(0,1fr)] lg:gap-5";
  return (
    <li className="flex items-start gap-2 border-t border-border py-3">
      {href ? (
        <Link href={href} className={`${shape} focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring`}>
          {body}
        </Link>
      ) : (
        <div className={shape}>{body}</div>
      )}
      {row.state === "live" && (
        <span className="shrink-0 rounded-md bg-primary px-2 font-bold leading-6 text-primary-foreground">{t("live")}</span>
      )}
      {upcoming && row.kind === "match" && !nobody && (
        <MatchBell alerts={alerts} id={row.id} name={[...names, ...what].join(", ")} />
      )}
    </li>
  );
});
