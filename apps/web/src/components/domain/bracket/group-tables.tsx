"use client";

import type { GroupStandings } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";

import { nrrText } from "@/lib/innings";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { tablePlaces } from "@/lib/places";
import { cn } from "@/lib/utils";

/** How many of each group go through: the knockout's first-round places shared by the groups. */
export function goingThrough(
  matches: LocalMatchRecord[],
  groups: number,
): number {
  const knockout = matches.filter((m) => m.stage === "KNOCKOUT");
  if (!knockout.length || !groups) return 0;
  const first = Math.min(...knockout.map((m) => m.round_number ?? 1));
  const places =
    knockout.filter((m) => (m.round_number ?? 1) === first).length * 2;
  return Math.floor(places / groups);
}

/** Whoever is level on everything shares a place, also at the border of those who go through. */
function withPlaces<T extends { tie_break?: string }>(rows: readonly T[]): { row: T; at: number }[] {
  const places = tablePlaces(rows);
  return rows.map((row, i) => ({ row, at: places[i] }));
}

/** Spec 012 Part C: each group's league table as cards (no tables on phones). */
export function GroupTables({
  groups,
  advance,
  innings = false,
}: {
  groups: GroupStandings[];
  advance: number;
  /** Spec 018: innings games show tied, no result and net run rate. */
  innings?: boolean;
}) {
  const t = useTranslations("bracketPage");
  const locale = useLocale();
  if (!groups.length) return null;
  return (
    <section className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-bold">{t("groupsTitle")}</h2>
        {advance > 0 && (
          <p className="text-base text-muted-foreground">
            {t("goThrough", { count: advance })}
          </p>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {groups.map((group) => (
          <div
            key={group.label}
            className="rounded-xl border border-border bg-card p-3"
          >
            <h3 className="pb-2 text-base font-bold">
              {t("groupN", { letter: group.label })}
            </h3>
            {group.rows.length === 0 ? (
              <p className="text-base text-muted-foreground">{t("groupEmpty")}</p>
            ) : (
              <ol className="space-y-1.5">
                {withPlaces(group.rows).map(({ row, at }) => (
                  <li
                    key={row.registration_id}
                    className={cn(
                      "rounded-lg px-3 py-2",
                      at <= advance ? "bg-primary/10" : "bg-muted/40",
                    )}
                  >
                    <div className="flex items-center gap-2">
                      <span className="w-5 text-base font-bold tabular-nums text-muted-foreground">
                        {at}
                      </span>
                      <span className="flex-1 font-semibold">
                        {pickField(locale, row, "display_name")}
                      </span>
                      <span className="text-base font-bold tabular-nums">
                        {t("points", { points: row.points })}
                      </span>
                    </div>
                    <p className="pl-7 text-base text-muted-foreground">
                      {innings
                        ? t("rowFactsInnings", {
                            played: row.played,
                            won: row.won,
                            lost: row.lost,
                            tied: row.drawn,
                            nr: row.no_result ?? 0,
                            nrr: nrrText(row.nrr),
                          })
                        : t("rowFacts", {
                            played: row.played,
                            won: row.won,
                            drawn: row.drawn,
                            lost: row.lost,
                            diff:
                              row.score_diff > 0
                                ? `+${row.score_diff}`
                                : String(row.score_diff),
                          })}
                    </p>
                    {row.tie_break && (
                      <p className="pl-7 text-base font-semibold text-amber-700 dark:text-amber-400">
                        {t.has(`tie.${row.tie_break}`)
                          ? t(`tie.${row.tie_break}`)
                          : t("tie.name")}
                      </p>
                    )}
                  </li>
                ))}
              </ol>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
