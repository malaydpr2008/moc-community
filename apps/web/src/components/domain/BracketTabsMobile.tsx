"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { Link } from "@/i18n/routing";
import { bracketRounds } from "@/lib/bracket";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { sideName } from "@/lib/draw";

interface BracketTabsMobileProps {
  matches: LocalMatchRecord[];
  canScore?: boolean;
  isInnings?: boolean;
  onSelectMatch?: (match: LocalMatchRecord) => void;
}

export function BracketTabsMobile({
  matches,
  canScore = false,
  isInnings = false,
  onSelectMatch,
}: BracketTabsMobileProps) {
  const t = useTranslations("events");

  const locale = useLocale();
  const rounds = bracketRounds(matches, locale, (n) => t("roundN", { n }));

  const [selectedRound, setSelectedRound] = useState<string>(rounds[0]?.key ?? "r1");
  const activeGroup = rounds.find((r) => r.key === selectedRound) ?? rounds[0];

  if (!activeGroup) {
    return (
      <div className="rounded-xl border border-dashed border-border bg-card p-6 text-center text-base text-muted-foreground lg:hidden">
        {t("noMatchesYet")}
      </div>
    );
  }

  return (
    <div className="space-y-4 lg:hidden">
      <div className="flex gap-2 overflow-x-auto pb-1">
        {rounds.map((r) => (
          <button
            key={r.key}
            type="button"
            onClick={() => setSelectedRound(r.key)}
            className={`min-h-12 shrink-0 rounded-full px-4 py-2 text-base font-semibold transition-colors ${
              r.key === activeGroup.key
                ? "bg-primary text-primary-foreground"
                : "border border-border bg-card text-muted-foreground"
            }`}
          >
            {r.label}
          </button>
        ))}
      </div>

      <div className="space-y-3">
        {activeGroup.matches.map((match) => {
          const isBye = Boolean(match.score_payload?.bye);
          const summary = String(match.score_payload?.summary ?? "");
          const aWon = match.winner_side === "A";
          const bWon = match.winner_side === "B";

          return (
            <div
              key={match.id}
              className={`rounded-xl border bg-card p-4 ${
                isBye ? "border-border/60 opacity-75" : "border-border"
              }`}
            >
              <div className="mb-2 flex items-center justify-between text-base text-muted-foreground">
                <span>{match.court_or_table || activeGroup.label}</span>
                <span className="rounded-full bg-muted px-2.5 py-0.5 font-semibold">
                  {isBye ? "BYE" : t(`matchStatus.${match.status}`, { defaultValue: match.status })}
                </span>
              </div>

              <div className="space-y-1.5">
                <div
                  className={`rounded-lg px-3 py-2 text-base ${
                    aWon
                      ? "border-l-4 border-emerald-600 bg-emerald-50/70 font-bold dark:bg-emerald-950/30"
                      : "bg-muted/30"
                  }`}
                >
                  {match.side_a_seed ? `#${match.side_a_seed} ` : ""}
                  {sideName(match.side_a_name, locale)}
                </div>
                <div
                  className={`rounded-lg px-3 py-2 text-base ${
                    bWon
                      ? "border-l-4 border-emerald-600 bg-emerald-50/70 font-bold dark:bg-emerald-950/30"
                      : "bg-muted/30"
                  }`}
                >
                  {match.side_b_seed ? `#${match.side_b_seed} ` : ""}
                  {sideName(match.side_b_name, locale)}
                </div>
              </div>

              {summary && !isBye && (
                <div className="mt-2.5 text-base font-semibold text-foreground tabular-nums">
                  {summary}
                </div>
              )}

              {canScore && !isBye && match.side_a_registration_id && match.side_b_registration_id && (
                isInnings ? (
                  <Link
                    href={`/work/scorecard/${match.id}`}
                    className="mt-3 inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-primary px-4 py-2 text-base font-semibold text-primary-foreground"
                  >
                    {t("scoreMatch")}
                  </Link>
                ) : onSelectMatch ? (
                  <button
                    type="button"
                    onClick={() => onSelectMatch(match)}
                    className="mt-3 inline-flex min-h-12 w-full items-center justify-center rounded-lg bg-primary px-4 py-2 text-base font-semibold text-primary-foreground"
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
  );
}
