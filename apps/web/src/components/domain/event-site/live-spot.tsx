"use client";

import type { LiveItem } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";

import { JobLine, ManageButton, Row, type RowJob } from "@/components/domain/event-site/match-row";
import { NowCard } from "@/components/domain/event-site/now-card";
import { timeInWords } from "@/lib/events/event-home";
import type { MatchRow } from "@/lib/events/find-match";
import type { Spot } from "@/lib/events/monitor";

/** What the live feed knows about this row: the points, or who is on stage. */
export const liveOf = (row: MatchRow, feed: readonly LiveItem[] | undefined) =>
  feed?.find((i) => (i.kind === "match" ? i.id === row.id : row.kind === "stage" && i.category_id === row.itemId));

/** One match, race or programme that runs, with its points in large numbers. */
export function LiveNow({
  row,
  item,
  slug,
  today,
  manage,
  job,
  bare = false,
}: {
  row: MatchRow;
  item: LiveItem | undefined;
  slug: string;
  today: string;
  manage?: string;
  job: RowJob | null;
  bare?: boolean;
}) {
  if (!item) {
    return (
      <ul className={bare ? "px-4 [&>li]:border-0" : "rounded-xl border border-border bg-card px-4 [&>li]:border-0"}>
        <Row row={row} slug={slug} today={today} manage={manage} {...job} />
      </ul>
    );
  }
  const about = [...row.names, row.game, row.group].filter(Boolean).join(", ");
  return (
    <div className={bare ? "" : "rounded-xl border border-border bg-card"}>
      <NowCard item={item} slug={slug} className="border-0 bg-transparent" />
      {(manage || job) && (
        <div className="grid gap-2 px-3 pb-3">
          {job && <JobLine job={job} about={about} />}
          {manage && <ManageButton href={manage} about={about} wide />}
        </div>
      )}
    </div>
  );
}

/** One place of the monitor where something runs, and what comes next there. */
export function LiveSpot({
  spot,
  feed,
  slug,
  today,
  manageOf,
  jobOf,
}: {
  spot: Spot;
  feed: readonly LiveItem[] | undefined;
  slug: string;
  today: string;
  manageOf: (row: MatchRow) => string | undefined;
  jobOf: (row: MatchRow) => RowJob | null;
}) {
  const t = useTranslations("monitor");
  const locale = useLocale();
  const next = spot.next;
  const names = next ? next.names.filter(Boolean).join(" – ") || [next.game, next.group].filter(Boolean).join(", ") : "";
  return (
    <li className="flex flex-col divide-y divide-border rounded-xl border-2 border-primary bg-card">
      {spot.live.map((row) => (
        <LiveNow key={row.id} bare row={row} item={liveOf(row, feed)} slug={slug} today={today} manage={manageOf(row)} job={jobOf(row)} />
      ))}
      {next && (
        <p className="mt-auto break-words px-4 py-3">
          <span className="text-muted-foreground">{t("next")} </span>
          {next.time && <strong className="tabular-nums">{timeInWords(locale, next.time)} </strong>}
          <span className="font-semibold">{names}</span>
          {spot.left > 1 && <span className="text-muted-foreground"> {t("more", { count: spot.left - 1 })}</span>}
        </p>
      )}
    </li>
  );
}
