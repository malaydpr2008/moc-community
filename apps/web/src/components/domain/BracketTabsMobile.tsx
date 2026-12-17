"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Link } from "@/i18n/routing";
import type { LocalMatchRecord } from "@/lib/offline/db";

interface BracketTabsMobileProps {
  matches: LocalMatchRecord[];
  canScore?: boolean;
}

export function BracketTabsMobile({ matches, canScore = false }: BracketTabsMobileProps) {
  const t = useTranslations("events");

  const roundsMap = new Map<number, { round: number; label: string; matches: LocalMatchRecord[] }>();
  for (const m of matches) {
    const r = m.round_number || 1;
    if (!roundsMap.has(r)) {
      roundsMap.set(r, { round: r, label: m.round_label || `Round ${r}`, matches: [] });
    }
    roundsMap.get(r)!.matches.push(m);
  }
  const rounds = Array.from(roundsMap.values())
    .sort((a, b) => a.round - b.round)
    .map((group) => ({
      ...group,
      matches: group.matches.sort((a, b) => (a.bracket_position ?? 0) - (b.bracket_position ?? 0)),
    }));

  const [selectedRound, setSelectedRound] = useState<number>(rounds[0]?.round ?? 1);
  const activeGroup = rounds.find((r) => r.round === selectedRound) ?? rounds[0];

  if (!activeGroup) {
    return (
      <div className="rounded-xl border border-dashed border-border bg-card p-6 text-center text-sm text-muted-foreground lg:hidden">
        {t("noMatchesYet")}
      </div>
    );
  }

  return (
    <div className="space-y-4 lg:hidden">
      <div className="flex gap-2 overflow-x-auto pb-1">
        {rounds.map((r) => (
          <button
            key={r.round}
            type="button"
            onClick={() => setSelectedRound(r.round)}
            className={`min-h-11 shrink-0 rounded-full px-4 py-2 text-xs font-semibold transition-colors ${
              r.round === activeGroup.round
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
              className={`rounded-xl border bg-card p-4 shadow-xs ${
                isBye ? "border-border/60 opacity-75" : "border-border"
              }`}
            >
              <div className="mb-2 flex items-center justify-between text-xs text-muted-foreground">
                <span>{match.court_or_table || match.round_label}</span>
                <span className="rounded-full bg-muted px-2.5 py-0.5 font-semibold">
                  {isBye ? "BYE" : t(`matchStatus.${match.status}`, { defaultValue: match.status })}
                </span>
              </div>

              <div className="space-y-1.5">
                <div
                  className={`rounded-lg px-3 py-2 text-sm ${
                    aWon
                      ? "border-l-4 border-emerald-600 bg-emerald-50/70 font-bold dark:bg-emerald-950/30"
                      : "bg-muted/30"
                  }`}
                >
                  {match.side_a_seed ? `#${match.side_a_seed} ` : ""}
                  {match.side_a_name}
                </div>
                <div
                  className={`rounded-lg px-3 py-2 text-sm ${
                    bWon
                      ? "border-l-4 border-emerald-600 bg-emerald-50/70 font-bold dark:bg-emerald-950/30"
                      : "bg-muted/30"
                  }`}
                >
                  {match.side_b_seed ? `#${match.side_b_seed} ` : ""}
                  {match.side_b_name}
                </div>
              </div>

              {summary && !isBye && (
                <div className="mt-2.5 text-sm font-semibold text-foreground tabular-nums">
                  {summary}
                </div>
              )}

              {canScore && !isBye && match.side_a_registration_id && match.side_b_registration_id && (
                <Link
                  href={`/work/score/${match.id}`}
                  className="mt-3 inline-flex min-h-11 w-full items-center justify-center rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground"
                >
                  {t("scoreMatch")}
                </Link>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
