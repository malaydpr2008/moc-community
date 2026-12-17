"use client";

import { useTranslations } from "next-intl";

import type { StandingsRowView } from "@/lib/events/standings";

interface StandingsTableProps {
  rows: StandingsRowView[];
}

export function StandingsTable({ rows }: StandingsTableProps) {
  const t = useTranslations("events");

  if (rows.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border bg-card p-6 text-center text-sm text-muted-foreground">
        {t("noStandingsYet")}
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-card shadow-xs">
      <table className="w-full min-w-[520px] border-collapse text-sm">
        <thead>
          <tr className="border-b border-border bg-muted/40 text-xs font-semibold text-muted-foreground uppercase">
            <th className="sticky left-0 z-10 bg-card px-4 py-3 text-left"># &amp; {t("participant")}</th>
            <th className="px-3 py-3 text-right tabular-nums">{t("standingsCols.played")}</th>
            <th className="px-3 py-3 text-right tabular-nums">{t("standingsCols.won")}</th>
            <th className="px-3 py-3 text-right tabular-nums">{t("standingsCols.drawn")}</th>
            <th className="px-3 py-3 text-right tabular-nums">{t("standingsCols.lost")}</th>
            <th className="px-3 py-3 text-right tabular-nums">{t("standingsCols.diff")}</th>
            <th className="px-4 py-3 text-right tabular-nums">{t("standingsCols.points")}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border/70">
          {rows.map((row, index) => (
            <tr
              key={row.registration_id}
              className={
                index < 2
                  ? "bg-emerald-50/40 dark:bg-emerald-950/20"
                  : "hover:bg-muted/20"
              }
            >
              <td className="sticky left-0 z-10 bg-inherit px-4 py-3 font-semibold text-foreground">
                <span className="mr-2 inline-flex h-5 w-5 items-center justify-center rounded-full bg-muted text-xs font-bold tabular-nums">
                  {index + 1}
                </span>
                <span>{row.display_name}</span>
              </td>
              <td className="px-3 py-3 text-right tabular-nums">{row.played}</td>
              <td className="px-3 py-3 text-right font-medium text-emerald-700 tabular-nums dark:text-emerald-400">
                {row.won}
              </td>
              <td className="px-3 py-3 text-right tabular-nums">{row.drawn}</td>
              <td className="px-3 py-3 text-right tabular-nums">{row.lost}</td>
              <td className="px-3 py-3 text-right tabular-nums">
                {row.score_diff > 0 ? `+${row.score_diff}` : row.score_diff}
              </td>
              <td className="px-4 py-3 text-right font-bold text-foreground tabular-nums">
                {row.points}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
