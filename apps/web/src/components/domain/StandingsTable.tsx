"use client";

import type { StandingsRow } from "@moc-community/api-client";
import { useLocale, useTranslations } from "next-intl";

import { nrrText } from "@/lib/innings";
import { pickField } from "@/lib/pick";
import { tablePlaces } from "@/lib/places";
import { cn } from "@/lib/utils";

interface StandingsTableProps {
  rows: StandingsRow[];
  /** Spec 018: innings games show tied, no result and net run rate (and order by it). */
  innings?: boolean;
}

export function StandingsTable({ rows, innings = false }: StandingsTableProps) {
  const t = useTranslations("events");
  const tTable = useTranslations("bracketPage");
  const locale = useLocale();

  if (rows.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border bg-card p-6 text-center text-base text-muted-foreground">
        {t("noStandingsYet")}
      </div>
    );
  }

  /** On the same points: why this one stands above the next. */
  const why = (row: StandingsRow) =>
    row.tie_break && (
      <p className="text-base font-semibold text-amber-700 dark:text-amber-400">
        {tTable(tTable.has(`tie.${row.tie_break}`) ? `tie.${row.tie_break}` : "tie.name")}
      </p>
    );
  const places = tablePlaces(rows);
  const diff = (row: StandingsRow) => (row.score_diff > 0 ? `+${row.score_diff}` : String(row.score_diff));
  const cols: { key: string; label: string; value: (row: StandingsRow) => string | number; className?: string }[] = [
    { key: "played", label: t("standingsCols.played"), value: (r) => r.played },
    {
      key: "won",
      label: t("standingsCols.won"),
      value: (r) => r.won,
      className: "font-medium text-emerald-700 dark:text-emerald-400",
    },
    { key: "lost", label: t("standingsCols.lost"), value: (r) => r.lost },
    ...(innings
      ? [
          { key: "tied", label: t("standingsCols.tied"), value: (r: StandingsRow) => r.drawn },
          { key: "nr", label: t("standingsCols.noResult"), value: (r: StandingsRow) => r.no_result ?? 0 },
          { key: "nrr", label: t("standingsCols.nrr"), value: (r: StandingsRow) => nrrText(r.nrr) },
        ]
      : [
          { key: "drawn", label: t("standingsCols.drawn"), value: (r: StandingsRow) => r.drawn },
          { key: "diff", label: t("standingsCols.diff"), value: diff },
        ]),
  ];

  return (
    <div className="space-y-2">
      {/* Phones: one card per side (no tables on phones). */}
      <ol className="space-y-2 sm:hidden">
        {rows.map((row, index) => (
          <li
            key={row.registration_id}
            className={cn(
              "rounded-xl border border-border bg-card p-3",
              places[index] <= 2 && "border-emerald-300 bg-emerald-50/40 dark:border-emerald-900 dark:bg-emerald-950/20",
            )}
          >
            <div className="flex items-center gap-2">
              <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-muted text-base font-bold tabular-nums">
                {places[index]}
              </span>
              <span className="flex-1 text-base font-semibold">{pickField(locale, row, "display_name")}</span>
              <span className="text-base font-bold tabular-nums">
                {row.points} {t("standingsCols.points")}
              </span>
            </div>
            <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 pl-8 text-base">
              {cols.map((c) => (
                <div key={c.key} className="flex gap-1">
                  <dt className="text-muted-foreground">{c.label}</dt>
                  <dd className={cn("font-semibold tabular-nums", c.className)}>{c.value(row)}</dd>
                </div>
              ))}
            </dl>
            <div className="pl-8">{why(row)}</div>
          </li>
        ))}
      </ol>

      <div className="hidden overflow-x-auto rounded-xl border border-border bg-card sm:block">
        <table className="w-full min-w-[520px] border-collapse text-base">
          <thead>
            <tr className="border-b border-border bg-muted/40 text-base font-semibold text-muted-foreground uppercase">
              <th className="sticky left-0 z-10 bg-card px-4 py-3 text-left"># &amp; {t("participant")}</th>
              {cols.map((c) => (
                <th key={c.key} className="px-3 py-3 text-right tabular-nums">
                  {c.label}
                </th>
              ))}
              <th className="px-4 py-3 text-right tabular-nums">{t("standingsCols.points")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/70">
            {rows.map((row, index) => (
              <tr
                key={row.registration_id}
                className={places[index] <= 2 ? "bg-emerald-50/40 dark:bg-emerald-950/20" : "hover:bg-muted/20"}
              >
                <td className="sticky left-0 z-10 bg-inherit px-4 py-3 font-semibold text-foreground">
                  <span className="mr-2 inline-flex h-5 w-5 items-center justify-center rounded-full bg-muted text-base font-bold tabular-nums">
                    {places[index]}
                  </span>
                  <span>{pickField(locale, row, "display_name")}</span>
                  {why(row)}
                </td>
                {cols.map((c) => (
                  <td key={c.key} className={cn("px-3 py-3 text-right tabular-nums", c.className)}>
                    {c.value(row)}
                  </td>
                ))}
                <td className="px-4 py-3 text-right font-bold text-foreground tabular-nums">{row.points}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {innings && <p className="text-base text-muted-foreground">{t("nrrHint")}</p>}
    </div>
  );
}
