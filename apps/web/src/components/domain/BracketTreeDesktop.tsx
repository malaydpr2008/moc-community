"use client";

import { useLocale, useTranslations } from "next-intl";

import { Link } from "@/i18n/routing";
import { bracketRounds } from "@/lib/bracket";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { sideName } from "@/lib/draw";

interface BracketTreeDesktopProps {
  matches: LocalMatchRecord[];
  canScore?: boolean;
  isInnings?: boolean;
  onSelectMatch?: (match: LocalMatchRecord) => void;
}

export function BracketTreeDesktop({
  matches,
  canScore = false,
  isInnings = false,
  onSelectMatch,
}: BracketTreeDesktopProps) {
  const t = useTranslations("events");

  const locale = useLocale();
  const rounds = bracketRounds(matches, locale, (n) => t("roundN", { n }));

  if (rounds.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center text-sm text-muted-foreground">
        {t("noMatchesYet")}
      </div>
    );
  }

  return (
    <div className="hidden overflow-x-auto pb-4 lg:block">
      <div className="flex min-w-max items-stretch gap-8">
        {rounds.map((round) => (
          <div key={round.key} className="flex w-72 flex-col">
            <div className="mb-3 rounded-lg bg-muted/60 px-3 py-1.5 text-center text-xs font-bold tracking-wide text-muted-foreground uppercase">
              {round.label}
            </div>
            <div className="flex flex-1 flex-col justify-around gap-4">
              {round.matches.map((match) => {
                const isBye = Boolean(match.score_payload?.bye);
                const summary = String(match.score_payload?.summary ?? "");
                const aWon = match.winner_side === "A";
                const bWon = match.winner_side === "B";

                return (
                  <div
                    key={match.id}
                    className={`rounded-xl border bg-card p-3 shadow-xs ${
                      isBye
                        ? "border-border/60 opacity-70"
                        : match.status === "COMPLETED" || match.status === "WALKOVER"
                          ? "border-emerald-300 dark:border-emerald-800"
                          : "border-border"
                    }`}
                  >
                    <div className="mb-2 flex items-center justify-between text-[11px] text-muted-foreground">
                      <span>{match.court_or_table || `#${match.bracket_position ?? ""}`}</span>
                      <span className="rounded-full bg-muted px-2 py-0.5 font-semibold">
                        {isBye ? "BYE" : t(`matchStatus.${match.status}`, { defaultValue: match.status })}
                      </span>
                    </div>

                    <div className="space-y-1.5">
                      <div
                        className={`flex items-center justify-between rounded-md px-2.5 py-1.5 text-sm ${
                          aWon
                            ? "border-l-4 border-emerald-600 bg-emerald-50/70 font-bold text-foreground dark:bg-emerald-950/30"
                            : "bg-muted/30 text-foreground"
                        }`}
                      >
                        <span className="truncate">
                          {match.side_a_seed ? `#${match.side_a_seed} ` : ""}
                          {sideName(match.side_a_name, locale)}
                        </span>
                      </div>
                      <div
                        className={`flex items-center justify-between rounded-md px-2.5 py-1.5 text-sm ${
                          bWon
                            ? "border-l-4 border-emerald-600 bg-emerald-50/70 font-bold text-foreground dark:bg-emerald-950/30"
                            : isBye
                              ? "bg-muted/20 italic text-muted-foreground"
                              : "bg-muted/30 text-foreground"
                        }`}
                      >
                        <span className="truncate">
                          {match.side_b_seed ? `#${match.side_b_seed} ` : ""}
                          {sideName(match.side_b_name, locale)}
                        </span>
                      </div>
                    </div>

                    {summary && !isBye && (
                      <div className="mt-2 text-xs font-semibold text-muted-foreground tabular-nums">
                        {summary}
                      </div>
                    )}

                    {canScore && !isBye && match.side_a_registration_id && match.side_b_registration_id && (
                      isInnings ? (
                        <Link
                          href={`/work/scorecard/${match.id}`}
                          className="mt-2.5 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-primary/10 px-3 py-1.5 text-xs font-semibold text-primary hover:bg-primary/20"
                        >
                          {t("scoreMatch")}
                        </Link>
                      ) : onSelectMatch ? (
                        <button
                          type="button"
                          onClick={() => onSelectMatch(match)}
                          className="mt-2.5 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-primary/10 px-3 py-1.5 text-xs font-semibold text-primary hover:bg-primary/20"
                        >
                          {t("scoreMatch")}
                        </button>
                      ) : null
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
