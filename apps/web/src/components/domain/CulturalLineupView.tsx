"use client";

import { Clock, MapPin, Radio } from "lucide-react";
import { useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { LocalPerformanceRecord } from "@/lib/offline/db";
import { pick } from "@/lib/pick";

interface Props {
  winnersPublished: boolean;
  performances: LocalPerformanceRecord[];
  villageByRegId?: Record<string, string>;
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
  winnersPublished,
  performances,
  villageByRegId = {},
  callingSessionStartsAt = null,
  callingStageLabel = "",
  callingStageLabelHi = "",
  nowOnStageSlot = null,
  upNextSlot = null,
}: Props) {
  const t = useTranslations("cultural");
  const tQueue = useTranslations("callingQueue");
  const locale = useLocale();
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
    Boolean(sessionStartText) ||
    Boolean(stageText) ||
    computedNowOnStage !== null ||
    computedUpNext !== null;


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

      {sortedLineup.length === 0 ? (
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
                  {winnersPublished && perf.computed_total_score != null && (
                    <strong className="text-lg tabular-nums">{perf.computed_total_score.toFixed(2)}</strong>
                  )}
                  {!winnersPublished && statusBadge(perf.status)}
                </div>
                {winnersPublished && (perf.public_judge_breakdown ?? []).length > 0 && (
                  <button
                    type="button"
                    aria-expanded={expandedId === perf.id}
                    onClick={() => setExpandedId(expandedId === perf.id ? null : perf.id)}
                    className="min-h-12 text-base font-semibold text-primary underline underline-offset-4"
                  >
                    {t(expandedId === perf.id ? "hideBreakdownBtn" : "publicBreakdownTitle")}
                  </button>
                )}
                {expandedId === perf.id && (
                  <ul className="w-full space-y-1.5">
                    {(perf.public_judge_breakdown ?? []).map((jb, i) => (
                      <li key={i} className="flex flex-wrap justify-between gap-2 rounded-lg bg-secondary px-3 py-2 tabular-nums">
                        <strong>{jb.judge_label}</strong>
                        <span>
                          {Object.entries(jb.criterion_scores)
                            .map(([k, v]) => `${k}: ${v}`)
                            .join(", ")}{" "}
                          <strong>= {jb.total_score}</strong>
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
      )}
    </div>
  );
}
