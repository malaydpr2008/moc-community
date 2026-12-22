"use client";

import { Clock, MapPin, Radio } from "lucide-react";
import { useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { LocalPerformanceRecord } from "@/lib/offline/db";
import { pick } from "@/lib/pick";

interface Props {
  templateType: string;
  winnersPublished: boolean;
  performances: LocalPerformanceRecord[];
  villageByRegId?: Record<string, string>;
  callingQueueLocked?: boolean;
  callingSessionStartsAt?: string | null;
  callingStageLabel?: string;
  callingStageLabelHi?: string;
  nowOnStageSlot?: number | null;
  upNextSlot?: number | null;
}

function formatSessionStart(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "Asia/Kolkata",
  }).format(d);
}

export function CulturalLineupView({
  templateType,
  winnersPublished,
  performances,
  villageByRegId = {},
  callingQueueLocked = false,
  callingSessionStartsAt = null,
  callingStageLabel = "",
  callingStageLabelHi = "",
  nowOnStageSlot = null,
  upNextSlot = null,
}: Props) {
  const t = useTranslations("cultural");
  const tQueue = useTranslations("callingQueue");
  const locale = useLocale();
  const isParticipation = templateType === "PARTICIPATION";
  const [tab, setTab] = useState<"lineup" | "winners">(
    winnersPublished && !isParticipation ? "winners" : "lineup",
  );
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const sortedLineup = useMemo(
    () => [...performances].sort((a, b) => a.order_number - b.order_number),
    [performances],
  );

  const computedNowOnStage =
    nowOnStageSlot ??
    sortedLineup.find((p) => p.status === "PERFORMING")?.order_number ??
    null;
  const computedUpNext =
    upNextSlot ??
    sortedLineup.find((p) => p.status === "UP_NEXT")?.order_number ??
    null;
  const stageText = pick(locale, callingStageLabel, callingStageLabelHi);
  const sessionStartText = formatSessionStart(callingSessionStartsAt, locale);
  const showCallingBanner =
    callingQueueLocked ||
    Boolean(sessionStartText) ||
    Boolean(stageText) ||
    computedNowOnStage !== null ||
    computedUpNext !== null;

  const winnersList = useMemo(() => {
    if (isParticipation) {
      return sortedLineup.filter((p) => Boolean(p.award_label));
    }
    if (!winnersPublished) return [];
    return [...performances]
      .filter((p) => p.final_rank != null || Boolean(p.award_label))
      .sort((a, b) => {
        const ra = a.final_rank ?? 9999;
        const rb = b.final_rank ?? 9999;
        if (ra !== rb) return ra - rb;
        return a.order_number - b.order_number;
      });
  }, [performances, sortedLineup, isParticipation, winnersPublished]);

  const statusBadge = (st: string) => {
    if (st === "PERFORMING") {
      return (
        <span className="rounded-full bg-primary px-3 py-1 text-base font-bold text-primary-foreground">
          {tQueue("statusPerforming")}
        </span>
      );
    }
    if (st === "UP_NEXT") {
      return (
        <span className="rounded-full bg-amber-100 px-3 py-1 text-base font-bold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
          {tQueue("statusUpNext")}
        </span>
      );
    }
    if (st === "COMPLETED") {
      return (
        <span className="rounded-full bg-emerald-100 px-3 py-1 text-base font-bold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
          {t("statusCompleted")}
        </span>
      );
    }
    if (st === "ABSENT") {
      return (
        <span className="rounded-full bg-secondary px-3 py-1 text-base font-semibold text-muted-foreground">
          {t("statusAbsent")}
        </span>
      );
    }
    return (
      <span className="rounded-full bg-secondary px-3 py-1 text-base font-semibold text-muted-foreground">
        {t("statusScheduled")}
      </span>
    );
  };

  return (
    <div className="space-y-4">
      {showCallingBanner && (
        <div className="space-y-2 rounded-xl bg-accent p-4">
          <div className="flex flex-wrap items-center gap-2">
            {computedNowOnStage !== null && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-primary px-3 py-1 text-base font-bold text-primary-foreground tabular-nums">
                <Radio className="h-4 w-4 shrink-0" aria-hidden="true" />
                {tQueue("nowOnStage", { slot: computedNowOnStage })}
              </span>
            )}
            {computedUpNext !== null && (
              <span className="inline-flex items-center rounded-full bg-amber-100 px-3 py-1 text-base font-bold text-amber-900 tabular-nums dark:bg-amber-950/60 dark:text-amber-200">
                {tQueue("upNextBanner", { slot: computedUpNext })}
              </span>
            )}
            {callingQueueLocked && (
              <span className="inline-flex items-center rounded-full bg-background px-3 py-1 text-base font-semibold">
                {tQueue("lockedBadge")}
              </span>
            )}
          </div>
          {(sessionStartText || stageText) && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-base font-medium text-foreground">
              {sessionStartText && (
                <span className="inline-flex items-center gap-1.5">
                  <Clock className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                  {tQueue("sessionStartsDisplay", { time: sessionStartText })}
                </span>
              )}
              {stageText && (
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                  {tQueue("stageDisplay", { stage: stageText })}
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {/* Sub-tabs: Lineup & Order | Final Winners / Highlights */}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setTab("lineup")}
          className={`min-h-12 rounded-lg border px-4 text-base font-semibold ${
            tab === "lineup"
              ? "border-primary bg-accent text-accent-foreground"
              : "border-input hover:border-primary"
          }`}
        >
          {t("tabLineup")} ({sortedLineup.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("winners")}
          className={`min-h-12 rounded-lg border px-4 text-base font-semibold ${
            tab === "winners"
              ? "border-primary bg-accent text-accent-foreground"
              : "border-input hover:border-primary"
          }`}
        >
          {isParticipation ? t("tabHighlights") : t("tabWinners")}
        </button>
      </div>

      {tab === "lineup" ? (
        sortedLineup.length === 0 ? (
          <div className="text-base text-muted-foreground">
            {t("emptyLineup")}
          </div>
        ) : (
          <div className="divide-y divide-border">
            {sortedLineup.map((perf) => (
              <div
                key={perf.id}
                className={`flex flex-wrap items-center justify-between gap-3 py-3 ${
                  perf.status === "PERFORMING"
                    ? "-mx-3 rounded-lg bg-accent px-3"
                    : ""
                }`}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="inline-flex w-9 shrink-0 text-[17px] font-bold text-primary tabular-nums">
                    {perf.order_number}.
                  </span>
                  <div className="min-w-0">
                    <p className="break-words text-base font-bold text-foreground">
                      {perf.performer_name}
                      {villageByRegId[perf.registration_id] ? (
                        <span className="ml-1.5 font-normal text-muted-foreground">
                          ({villageByRegId[perf.registration_id]})
                        </span>
                      ) : null}
                    </p>
                    {perf.title_or_topic && (
                      <p className="break-words text-base text-muted-foreground">
                        “{perf.title_or_topic}”
                      </p>
                    )}
                    {perf.performer_age_group && (
                      <p className="text-base text-muted-foreground">{perf.performer_age_group}</p>
                    )}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {perf.award_label && (
                    <span className="rounded-full bg-amber-100 px-3 py-1 text-base font-bold text-amber-900 dark:bg-amber-950 dark:text-amber-200">
                      ★ {perf.award_label}
                    </span>
                  )}
                  {statusBadge(perf.status)}
                </div>
              </div>
            ))}
          </div>
        )
      ) : !isParticipation && !winnersPublished ? (
        <div className="text-base text-muted-foreground">
          {t("winnersNotPublishedYet")}
        </div>
      ) : winnersList.length === 0 ? (
        <div className="text-base text-muted-foreground">
          {t("noHighlightsYet")}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {winnersList.map((perf) => {
            const breakdown = perf.public_judge_breakdown ?? [];
            const isExpanded = expandedId === perf.id;
            return (
              <div key={perf.id} className="border-t border-border py-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {perf.final_rank != null && (
                        <span className="rounded-full bg-primary px-2.5 py-0.5 text-base font-extrabold text-primary-foreground tabular-nums">
                          {t("rankBadge", { rank: perf.final_rank })}
                        </span>
                      )}
                      {perf.award_label && (
                        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-base font-bold text-amber-900 dark:bg-amber-950 dark:text-amber-200">
                          ★ {perf.award_label}
                        </span>
                      )}
                    </div>
                    <h3 className="mt-2 text-base font-bold text-foreground">
                      {perf.performer_name}
                      {villageByRegId[perf.registration_id] ? (
                        <span className="ml-1.5 text-base font-normal text-muted-foreground">
                          ({villageByRegId[perf.registration_id]})
                        </span>
                      ) : null}
                    </h3>
                    {perf.title_or_topic && (
                      <p className="text-base text-muted-foreground">
                        “{perf.title_or_topic}”
                      </p>
                    )}
                    {perf.performer_age_group && (
                      <p className="mt-0.5 text-base text-muted-foreground">
                        {perf.performer_age_group}
                      </p>
                    )}
                  </div>

                  {!isParticipation && perf.computed_total_score != null && (
                    <div className="rounded-xl px-3 text-right">
                      <p className="text-base font-semibold text-muted-foreground">
                        {t("computedMeanLabel")}
                      </p>
                      <p className="text-lg font-bold tabular-nums">
                        {perf.computed_total_score.toFixed(2)}
                      </p>
                    </div>
                  )}
                </div>

                {breakdown.length > 0 && (
                  <div className="mt-3 border-t border-border pt-2">
                    <button
                      type="button"
                      onClick={() => setExpandedId(isExpanded ? null : perf.id)}
                      className="min-h-12 text-base font-semibold text-primary underline underline-offset-4"
                    >
                      {isExpanded ? t("hideBreakdownBtn") : t("publicBreakdownTitle")} (
                      {breakdown.length})
                    </button>
                    {isExpanded && (
                      <div className="mt-2 space-y-1.5">
                        {breakdown.map((jb, i) => (
                          <div
                            key={`${perf.id}-jb-${i}`}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-secondary px-3 py-2 text-base"
                          >
                            <span className="font-bold ">
                              {jb.judge_label}
                            </span>
                            <div className="flex flex-wrap items-center gap-2 text-muted-foreground tabular-nums">
                              {Object.entries(jb.criterion_scores).map(([k, v]) => (
                                <span key={k}>
                                  {k}: <strong>{v}</strong>
                                </span>
                              ))}
                              <span className="font-bold text-foreground">
                                = {jb.total_score}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
