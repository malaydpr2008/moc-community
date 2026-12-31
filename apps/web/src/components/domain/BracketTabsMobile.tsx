"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";

import { bracketRounds } from "@/lib/bracket";
import type { LocalMatchRecord } from "@/lib/offline/db";
import { sideIn } from "@/lib/draw";
import { dayAndTime } from "@/lib/events/event-home";
import { Link } from "@/i18n/routing";

interface BracketTabsMobileProps {
  matches: LocalMatchRecord[];
  /** The event: then a tap on a match opens it. */
  slug?: string;
}

export function BracketTabsMobile({
  matches,
  slug,
}: BracketTabsMobileProps) {
  const t = useTranslations("events");
  const tLive = useTranslations("live");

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

          const look = `block rounded-xl border bg-card p-4 ${isBye ? "border-border/60 opacity-75" : "border-border"}`;
          const when = match.status === "SCHEDULED" && match.scheduled_at ? dayAndTime(locale, match.scheduled_at) : "";
          const card = (
            <>
              <div className="mb-2 flex items-start justify-between gap-3 text-base text-muted-foreground">
                <span className="min-w-0 break-words">{[match.court_or_table, when].filter(Boolean).join(", ") || activeGroup.label}</span>
                <span className="shrink-0 rounded-full bg-muted px-2.5 py-0.5 font-semibold">
                  {isBye ? "BYE" : t(match.score_payload?.nobody_came ? "matchStatus.nobodyCame" : `matchStatus.${match.status}`, { defaultValue: match.status })}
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
                  {sideIn(locale, match, "a") || tLive("tbd")}
                </div>
                <div
                  className={`rounded-lg px-3 py-2 text-base ${
                    bWon
                      ? "border-l-4 border-emerald-600 bg-emerald-50/70 font-bold dark:bg-emerald-950/30"
                      : "bg-muted/30"
                  }`}
                >
                  {match.side_b_seed ? `#${match.side_b_seed} ` : ""}
                  {sideIn(locale, match, "b") || tLive("tbd")}
                </div>
              </div>

              {summary && !isBye && (
                <div className="mt-2.5 text-base font-semibold text-foreground tabular-nums">
                  {summary}
                </div>
              )}
            </>
          );
          return slug && !isBye ? (
            <Link key={match.id} href={`/events/${slug}/matches/${match.id}`} className={`${look} hover:border-primary`}>
              {card}
            </Link>
          ) : (
            <div key={match.id} className={look}>
              {card}
            </div>
          );
        })}
      </div>
    </div>
  );
}
