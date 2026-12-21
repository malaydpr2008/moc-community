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
        <span className="rounded-full bg-indigo-600 px-3 py-1 text-base font-bold text-white">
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
        <span className="rounded-full bg-stone-200 px-3 py-1 text-base font-semibold text-stone-600 dark:bg-stone-800 dark:text-stone-400">
          {t("statusAbsent")}
        </span>
      );
    }
    return (
      <span className="rounded-full bg-stone-100 px-3 py-1 text-base font-semibold text-stone-700 dark:bg-stone-800 dark:text-stone-300">
        {t("statusScheduled")}
      </span>
    );
  };

  return (
    <div className="space-y-4">
      {showCallingBanner && (
        <div className="space-y-2 rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 dark:border-indigo-900 dark:bg-indigo-950/40">
          <div className="flex flex-wrap items-center gap-2">
            {computedNowOnStage !== null && (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-600 px-3 py-1 text-base font-bold text-white tabular-nums">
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
              <span className="inline-flex items-center rounded-full border border-indigo-300 bg-background px-3 py-1 text-base font-semibold text-indigo-800 dark:border-indigo-800 dark:text-indigo-200">
                {tQueue("lockedBadge")}
              </span>
            )}
          </div>
          {(sessionStartText || stageText) && (
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-base font-medium text-foreground">
              {sessionStartText && (
                <span className="inline-flex items-center gap-1.5">
                  <Clock className="h-4 w-4 shrink-0 text-indigo-700 dark:text-indigo-300" aria-hidden="true" />
                  {tQueue("sessionStartsDisplay", { time: sessionStartText })}
                </span>
              )}
              {stageText && (
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-4 w-4 shrink-0 text-indigo-700 dark:text-indigo-300" aria-hidden="true" />
                  {tQueue("stageDisplay", { stage: stageText })}
                </span>
              )}
            </div>
          )}
        </div>
      )}

      {/* Sub-tabs: Lineup & Order | Final Winners / Highlights */}
      <div className="flex gap-2 border-b border-stone-200 pb-2 dark:border-stone-800">
        <button
          type="button"
          onClick={() => setTab("lineup")}
          className={`min-h-12 rounded-lg px-4 py-2 text-base font-bold transition ${
            tab === "lineup"
              ? "bg-indigo-600 text-white shadow-sm"
              : "bg-stone-100 text-stone-700 hover:bg-stone-200 dark:bg-stone-800 dark:text-stone-300"
          }`}
        >
          {t("tabLineup")} ({sortedLineup.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("winners")}
          className={`min-h-12 rounded-lg px-4 py-2 text-base font-bold transition ${
            tab === "winners"
              ? "bg-indigo-600 text-white shadow-sm"
              : "bg-stone-100 text-stone-700 hover:bg-stone-200 dark:bg-stone-800 dark:text-stone-300"
          }`}
        >
          {isParticipation ? t("tabHighlights") : t("tabWinners")}
        </button>
      </div>

      {tab === "lineup" ? (
        sortedLineup.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-8 text-center text-base text-stone-500 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-400">
            {t("emptyLineup")}
          </div>
        ) : (
          <div className="space-y-2.5">
            {sortedLineup.map((perf) => (
              <div
                key={perf.id}
                className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-white p-3.5 shadow-sm dark:bg-stone-900 ${
                  perf.status === "PERFORMING"
                    ? "border-indigo-500 ring-2 ring-indigo-200 dark:ring-indigo-900"
                    : perf.status === "UP_NEXT"
                      ? "border-amber-400 dark:border-amber-700"
                      : "border-stone-200 dark:border-stone-800"
                }`}
              >
                <div className="flex min-w-0 items-center gap-3">
                  <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-base font-extrabold text-white tabular-nums">
                    #{perf.order_number}
                  </span>
                  <div className="min-w-0">
                    <p className="break-words text-base font-bold text-stone-900 dark:text-stone-100">
                      {perf.performer_name}
                      {villageByRegId[perf.registration_id] ? (
                        <span className="ml-1.5 font-normal text-stone-500">
                          ({villageByRegId[perf.registration_id]})
                        </span>
                      ) : null}
                    </p>
                    {perf.title_or_topic && (
                      <p className="break-words text-base font-medium text-indigo-700 dark:text-indigo-300">
                        “{perf.title_or_topic}”
                      </p>
                    )}
                    {perf.performer_age_group && (
                      <p className="text-base text-stone-500">{perf.performer_age_group}</p>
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
        <div className="rounded-2xl border border-indigo-200 bg-indigo-50/60 p-8 text-center text-sm font-medium text-indigo-900 dark:border-indigo-900 dark:bg-indigo-950/40 dark:text-indigo-200">
          {t("winnersNotPublishedYet")}
        </div>
      ) : winnersList.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-8 text-center text-sm text-stone-500 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-400">
          {t("noHighlightsYet")}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {winnersList.map((perf) => {
            const breakdown = perf.public_judge_breakdown ?? [];
            const isExpanded = expandedId === perf.id;
            const podiumRing =
              perf.final_rank === 1
                ? "border-amber-400 bg-amber-50/50 dark:border-amber-600 dark:bg-amber-950/20"
                : perf.final_rank === 2
                  ? "border-stone-300 bg-stone-50/60 dark:border-stone-600 dark:bg-stone-900"
                  : perf.final_rank === 3
                    ? "border-orange-300 bg-orange-50/40 dark:border-orange-800 dark:bg-orange-950/20"
                    : "border-indigo-200 bg-white dark:border-indigo-900 dark:bg-stone-900";

            return (
              <div key={perf.id} className={`rounded-2xl border p-4 shadow-sm ${podiumRing}`}>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {perf.final_rank != null && (
                        <span className="rounded-full bg-indigo-600 px-2.5 py-0.5 text-sm font-extrabold text-white tabular-nums">
                          {t("rankBadge", { rank: perf.final_rank })}
                        </span>
                      )}
                      {perf.award_label && (
                        <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-bold text-amber-900 dark:bg-amber-950 dark:text-amber-200">
                          ★ {perf.award_label}
                        </span>
                      )}
                    </div>
                    <h3 className="mt-2 text-base font-bold text-stone-900 dark:text-stone-100">
                      {perf.performer_name}
                      {villageByRegId[perf.registration_id] ? (
                        <span className="ml-1.5 text-sm font-normal text-stone-500">
                          ({villageByRegId[perf.registration_id]})
                        </span>
                      ) : null}
                    </h3>
                    {perf.title_or_topic && (
                      <p className="text-sm font-medium text-indigo-700 dark:text-indigo-300">
                        “{perf.title_or_topic}”
                      </p>
                    )}
                    {perf.performer_age_group && (
                      <p className="mt-0.5 text-sm text-stone-500">
                        {perf.performer_age_group}
                      </p>
                    )}
                  </div>

                  {!isParticipation && perf.computed_total_score != null && (
                    <div className="rounded-xl bg-white/80 px-3 py-1.5 text-right dark:bg-stone-950/80">
                      <p className="text-sm font-semibold uppercase text-stone-500">
                        {t("computedMeanLabel")}
                      </p>
                      <p className="text-lg font-extrabold text-indigo-700 tabular-nums dark:text-indigo-300">
                        {perf.computed_total_score.toFixed(2)}
                      </p>
                    </div>
                  )}
                </div>

                {breakdown.length > 0 && (
                  <div className="mt-3 border-t border-stone-200 pt-2 dark:border-stone-800">
                    <button
                      type="button"
                      onClick={() => setExpandedId(isExpanded ? null : perf.id)}
                      className="text-sm font-semibold text-indigo-700 hover:underline dark:text-indigo-300"
                    >
                      {isExpanded ? t("hideBreakdownBtn") : t("publicBreakdownTitle")} (
                      {breakdown.length})
                    </button>
                    {isExpanded && (
                      <div className="mt-2 space-y-1.5">
                        {breakdown.map((jb, i) => (
                          <div
                            key={`${perf.id}-jb-${i}`}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-white/90 px-2.5 py-1.5 text-sm dark:bg-stone-950/70"
                          >
                            <span className="font-bold text-stone-800 dark:text-stone-200">
                              {jb.judge_label}
                            </span>
                            <div className="flex flex-wrap items-center gap-2 text-stone-600 tabular-nums dark:text-stone-300">
                              {Object.entries(jb.criterion_scores).map(([k, v]) => (
                                <span key={k}>
                                  {k}: <strong>{v}</strong>
                                </span>
                              ))}
                              <span className="font-extrabold text-indigo-700 dark:text-indigo-300">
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
