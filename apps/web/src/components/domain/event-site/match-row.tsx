"use client";

import { ChevronRight, Pencil, SlidersHorizontal } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { MatchBell, type useMatchAlerts } from "@/components/domain/live/match-bell";
import { Link } from "@/i18n/routing";
import { timeInWords } from "@/lib/events/event-home";
import type { MatchRow } from "@/lib/events/find-match";
import { dayLabel } from "@/lib/live";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

/** "21-15" must not break between its two numbers. */
const together = (score: string) => score.replace(/(\d)\s?[-–]\s?(\d)/g, "$1\u2060–\u2060$2");

/** What an admin or a volunteer can do about its scorer (spec 058). */
export interface RowJob {
  href: string;
  text: string;
  strong: boolean;
}

/** The scorer of a match as one line under it. A plain link: the sheet opens over this page. */
export function JobLine({ job, about, className }: { job: RowJob; about: string; className?: string }) {
  // A "#" opens over this page, any other address is a page of its own.
  const To = job.href.startsWith("#") ? "a" : Link;
  return (
    <To
      href={job.href}
      aria-label={`${job.text}: ${about}`}
      className={cn(
        "flex min-h-12 w-full items-center gap-2 rounded-lg px-3 font-semibold focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        job.strong ? "bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-100" : "bg-secondary",
        className,
      )}
    >
      <Pencil className="h-5 w-5 shrink-0" aria-hidden="true" />
      <span className="min-w-0 flex-1 break-words">{job.text}</span>
      <ChevronRight className="h-5 w-5 shrink-0" aria-hidden="true" />
    </To>
  );
}

/** "Manage", beside a match: only admins see it. Black always means staff. */
export function ManageButton({ href, about, wide = false }: { href: string; about: string; wide?: boolean }) {
  const t = useTranslations("findMatch");
  return (
    <a
      href={href}
      aria-label={`${t("manage")}: ${about}`}
      className={cn(
        "flex min-h-12 shrink-0 items-center justify-center rounded-lg bg-stone-900 font-bold text-white hover:bg-stone-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring dark:bg-stone-700",
        wide ? "w-full gap-2 px-4" : "w-12",
      )}
    >
      <SlidersHorizontal className="h-5 w-5 shrink-0" aria-hidden="true" />
      {wide && t("manage")}
    </a>
  );
}

/** One match, race or stage programme of the schedule: when, who, what, where and how it ended (spec 057). */
export const Row = React.memo(function Row({
  row,
  slug,
  today,
  alerts,
  manage,
  href: jobHref = "",
  text: jobText = "",
  strong = false,
}: {
  row: MatchRow;
  slug: string;
  today: string;
  /** Without it there is no bell. */
  alerts?: ReturnType<typeof useMatchAlerts>;
  /** For admins: where this match is run. It takes the place of the bell, which is on the page of the match. */
  manage?: string;
} & Partial<RowJob>) {
  const t = useTranslations("findMatch");
  const tRally = useTranslations("rally");
  const locale = useLocale();
  const upcoming = row.state === "upcoming";
  const nobody = row.names.every((n) => !n);
  const drawn = row.from.some(Boolean);
  const comesFrom = (i: number) => {
    const from = row.from[i];
    if (!from) return t("notKnown");
    return t(from.who, { round: [pickField(locale, from, "round"), from.number || ""].filter(Boolean).join(" ") });
  };
  const names = row.kind === "match" && (!nobody || drawn) ? row.names.map((n, i) => n || comesFrom(i)) : row.names.filter(Boolean);
  const what = [row.game, row.group, row.round].filter(Boolean);
  // Without names the game itself is the headline.
  const title = names.length ? names : what.splice(0, 1);
  const about = [...title, ...what].join(", ");
  const result =
    row.sets && row.winner
      ? `${tRally("wonSets", { side: row.winner, a: row.sets.a, b: row.sets.b })} (${together(row.sets.points)})`
      : [row.winner && t("won", { name: row.winner }), together(row.score)].filter(Boolean).join(", ");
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
        {row.onStage && (
          <span className="block">
            {t("onStage")} <strong>{row.onStage}</strong>
          </span>
        )}
        {row.kind === "match" && nobody && !drawn && <span className="block">{t("sidesNotKnown")}</span>}
        {what.length > 0 && <span className="block text-muted-foreground">{what.join(", ")}</span>}
        {row.place && <span className="block text-muted-foreground">{row.place}</span>}
        {result && <span className="block font-bold text-emerald-800 dark:text-emerald-300">{result}</span>}
      </span>
    </>
  );
  const shape = "group grid min-h-12 min-w-0 flex-1 grid-cols-[5.25rem_minmax(0,1fr)] gap-2.5 rounded-md lg:grid-cols-[8rem_minmax(0,1fr)] lg:gap-5";
  return (
    <li className="flex flex-wrap items-start gap-2 border-t border-border py-3">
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
      {manage ? (
        <ManageButton href={manage} about={about} />
      ) : (
        alerts && upcoming && row.kind === "match" && !nobody && <MatchBell alerts={alerts} id={row.id} name={[...names, ...what].join(", ")} />
      )}
      {jobHref && <JobLine job={{ href: jobHref, text: jobText, strong }} about={about} />}
    </li>
  );
});
