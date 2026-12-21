"use client";

import { useMemo, useState } from "react";
import { useTranslations } from "next-intl";
import { localDb, type LocalJudgeScoreRecord, type LocalPerformanceRecord } from "@/lib/offline/db";
import {
  computeJudgeTotal,
  computeRubricMaxTotal,
  type JudgeRubricConfig,
} from "@/lib/events/templates";
import {
  dismissRejectedMutation,
  enqueueJudgeScoreMutation,
  generateUuidV4,
} from "@/lib/offline/sync-client";
import { useSync } from "@/components/domain/sync-provider";

interface Props {
  categoryId: string;
  categoryName: string;
  moduleName: string;
  festivalTitle: string;
  winnersPublished: boolean;
  locked?: boolean;
  rubricConfig: JudgeRubricConfig;
  judgeMemberId: string;
  judgeName: string;
  performances: LocalPerformanceRecord[];
  scoresByEntryId: Record<string, LocalJudgeScoreRecord>;
  onScoreSaved: (saved: LocalJudgeScoreRecord) => void;
  onScoreRemoved?: (entryId: string) => void;
  onSyncRejected?: (info: {
    entryId: string;
    scoreId: string;
    mutationId: string;
    errorCode: string;
    prevScore: LocalJudgeScoreRecord | undefined;
  }) => void;
}

export function JudgeRubricSheet({
  categoryId,
  categoryName,
  moduleName,
  festivalTitle,
  winnersPublished,
  locked = false,
  rubricConfig,
  judgeMemberId,
  judgeName,
  performances,
  scoresByEntryId,
  onScoreSaved,
  onScoreRemoved,
  onSyncRejected,
}: Props) {
  const t = useTranslations("cultural");
  const tReq = useTranslations("requests");
  const { syncNow, refreshLocalState } = useSync();
  const isLocked = winnersPublished || locked;

  const sortedPerformances = useMemo(
    () => [...performances].sort((a, b) => a.order_number - b.order_number),
    [performances],
  );

  const [selectedId, setSelectedId] = useState<string>(sortedPerformances[0]?.id ?? "");
  const [localDrafts, setLocalDrafts] = useState<
    Record<string, { criterion_scores: Record<string, number>; comment: string }>
  >({});
  const [toast, setToast] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const activePerf =
    sortedPerformances.find((p) => p.id === selectedId) ?? sortedPerformances[0] ?? null;

  const existingScore = activePerf ? scoresByEntryId[activePerf.id] : undefined;

  const activeDraft = useMemo(() => {
    if (!activePerf) return { criterion_scores: {} as Record<string, number>, comment: "" };
    if (localDrafts[activePerf.id]) return localDrafts[activePerf.id];
    return {
      criterion_scores: { ...(existingScore?.criterion_scores ?? {}) },
      comment: existingScore?.comment ?? "",
    };
  }, [activePerf, localDrafts, existingScore]);

  const scoredCount = useMemo(
    () => sortedPerformances.filter((p) => scoresByEntryId[p.id]?.is_submitted).length,
    [sortedPerformances, scoresByEntryId],
  );

  const maxTotal = useMemo(() => computeRubricMaxTotal(rubricConfig), [rubricConfig]);
  const liveTotal = useMemo(
    () => computeJudgeTotal(rubricConfig, activeDraft.criterion_scores),
    [rubricConfig, activeDraft.criterion_scores],
  );

  const setCriterionValue = (key: string, maxScore: number, rawVal: number) => {
    if (!activePerf || isLocked) return;
    const clamped = Math.min(Math.max(Math.round(rawVal * 2) / 2, 0), maxScore);
    setErrorMsg(null);
    setLocalDrafts((prev) => ({
      ...prev,
      [activePerf.id]: {
        criterion_scores: {
          ...activeDraft.criterion_scores,
          [key]: clamped,
        },
        comment: activeDraft.comment,
      },
    }));
  };

  const setComment = (val: string) => {
    if (!activePerf || isLocked) return;
    setLocalDrafts((prev) => ({
      ...prev,
      [activePerf.id]: {
        criterion_scores: activeDraft.criterion_scores,
        comment: val,
      },
    }));
  };

  const handleSave = async (isSubmitted: boolean) => {
    if (!activePerf || isLocked) return;
    setErrorMsg(null);
    setToast(null);

    if (isSubmitted) {
      const missing = rubricConfig.criteria.some((c) => {
        const v = activeDraft.criterion_scores[c.key];
        return typeof v !== "number" || !Number.isFinite(v) || v < 0 || v > c.max_score;
      });
      if (missing) {
        setErrorMsg(t("scoreRangeError"));
        return;
      }
    }

    setSaving(true);
    const prevScore = existingScore;
    const scoreId = existingScore?.id ?? generateUuidV4();
    const baseVersion = existingScore?.version ?? 0;
    const totalScore = computeJudgeTotal(rubricConfig, activeDraft.criterion_scores);

    const localRecord: LocalJudgeScoreRecord = {
      id: scoreId,
      entry_id: activePerf.id,
      category_id: categoryId,
      judge_member_id: judgeMemberId,
      criterion_scores: { ...activeDraft.criterion_scores },
      total_score: totalScore,
      comment: activeDraft.comment,
      is_submitted: isSubmitted,
      version: baseVersion || 1,
      updated_at: new Date().toISOString(),
    };

    const outboxItem = await enqueueJudgeScoreMutation({
      scoreId,
      baseVersion,
      payload: {
        entry_id: activePerf.id,
        judge_member_id: judgeMemberId,
        criterion_scores: localRecord.criterion_scores,
        comment: localRecord.comment,
        is_submitted: isSubmitted,
      },
      localRecord,
      summary: `${moduleName} #${activePerf.order_number} ${activePerf.performer_name} (${totalScore})`,
    });

    onScoreSaved(localRecord);
    await refreshLocalState();
    setToast(t("savedLocallyToast"));

    if (typeof navigator === "undefined" || navigator.onLine) {
      try {
        await syncNow();
        const afterOutbox = await localDb.sync_outbox.get(outboxItem.mutation_id);
        if (afterOutbox?.status === "REJECTED") {
          setToast(null);
          const code = (afterOutbox.error_message ?? "").trim();
          if (code === "activity_not_live_confirm_override") {
            onSyncRejected?.({
              entryId: activePerf.id,
              scoreId,
              mutationId: outboxItem.mutation_id,
              errorCode: code,
              prevScore,
            });
            await refreshLocalState();
            setSaving(false);
            return;
          }
          await dismissRejectedMutation(outboxItem.mutation_id).catch(() => {});
          if (prevScore) {
            await localDb.judge_scores.put(prevScore).catch(() => {});
            onScoreSaved(prevScore);
          } else {
            await localDb.judge_scores.delete(scoreId).catch(() => {});
            onScoreRemoved?.(activePerf.id);
          }
          onSyncRejected?.({
            entryId: activePerf.id,
            scoreId,
            mutationId: outboxItem.mutation_id,
            errorCode: code,
            prevScore,
          });
          if (code !== "activity_not_live") {
            const msg =
              /^[a-z0-9_]+$/i.test(code) && tReq.has(`syncErrorCode.${code}`)
                ? tReq(`syncErrorCode.${code}`)
                : tReq("syncErrorCode.generic");
            setErrorMsg(msg);
          }
          await refreshLocalState();
          setSaving(false);
          return;
        }
        if (afterOutbox) {
          setToast(t("savedLocallyToast"));
        } else {
          const refreshed = await localDb.judge_scores.get(scoreId);
          if (refreshed) onScoreSaved(refreshed);
          setToast(t("scoreSyncedToast"));
        }
      } catch {
        // Keep savedLocallyToast if network failed mid-sync
      }
    }

    setSaving(false);
  };

  if (sortedPerformances.length === 0) {
    return (
      <div className="rounded-xl border border-indigo-200 bg-white p-6 text-center dark:border-indigo-900 dark:bg-stone-900">
        <p className="text-sm text-stone-600 dark:text-stone-300">{t("emptyLineup")}</p>
      </div>
    );
  }

  return (
    <div className="space-y-4 pb-24">
      {/* Indigo Cultural Header */}
      <div className="rounded-2xl bg-indigo-600 p-4 text-white shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-xs font-medium text-indigo-100">
              {festivalTitle} · {moduleName}
            </p>
            <h1 className="text-lg font-bold sm:text-xl">{categoryName}</h1>
            <p className="text-xs text-indigo-100">{judgeName}</p>
          </div>
          <div className="flex flex-col items-end gap-1">
            <span className="rounded-full bg-white/20 px-3 py-1 text-xs font-bold tabular-nums">
              {t("scoredProgress", { scored: scoredCount, total: sortedPerformances.length })}
            </span>
            {winnersPublished && (
              <span className="rounded-full bg-amber-400 px-2.5 py-0.5 text-[11px] font-bold text-stone-900">
                {t("winnersPublishedBadge")}
              </span>
            )}
          </div>
        </div>
        <p className="mt-2 text-xs text-indigo-100/90">{t("judgeIsolationNotice")}</p>
      </div>

      {winnersPublished && (
        <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm font-medium text-amber-900 dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-200">
          {t("winnersLockedBanner")}
        </div>
      )}

      {/* Responsive layout: Mobile horizontal performer strip + Desktop sidebar */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Performer Strip / Sidebar */}
        <div className="lg:col-span-4">
          <div className="flex gap-2 overflow-x-auto pb-2 lg:flex-col lg:overflow-x-visible">
            {sortedPerformances.map((perf) => {
              const sc = scoresByEntryId[perf.id];
              const isSelected = activePerf?.id === perf.id;
              const isAbsent = perf.status === "ABSENT";
              return (
                <button
                  key={perf.id}
                  type="button"
                  onClick={() => {
                    setSelectedId(perf.id);
                    setErrorMsg(null);
                    setToast(null);
                  }}
                  className={`flex min-h-12 shrink-0 items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-left transition lg:w-full ${
                    isSelected
                      ? "border-indigo-600 bg-indigo-50 text-indigo-950 shadow-sm dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-100"
                      : "border-stone-200 bg-white text-stone-800 hover:border-indigo-300 dark:border-stone-800 dark:bg-stone-900 dark:text-stone-200"
                  }`}
                >
                  <div className="min-w-0">
                    <span className="text-xs font-bold text-indigo-600 tabular-nums dark:text-indigo-400">
                      #{perf.order_number}
                    </span>{" "}
                    <span className="truncate text-sm font-semibold">{perf.performer_name}</span>
                    {perf.title_or_topic && (
                      <p className="hidden truncate text-xs text-stone-500 lg:block">
                        {perf.title_or_topic}
                      </p>
                    )}
                  </div>
                  <div className="shrink-0 text-xs font-bold tabular-nums">
                    {isAbsent ? (
                      <span className="rounded bg-stone-200 px-1.5 py-0.5 text-stone-600 dark:bg-stone-800 dark:text-stone-400">
                        {t("statusAbsent")}
                      </span>
                    ) : sc?.is_submitted ? (
                      <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
                        ✓ {sc.total_score}
                      </span>
                    ) : sc ? (
                      <span className="rounded bg-amber-100 px-1.5 py-0.5 text-amber-800 dark:bg-amber-950 dark:text-amber-200">
                        • {sc.total_score}
                      </span>
                    ) : (
                      <span className="text-stone-400">—</span>
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Active Performer Rubric Card */}
        {activePerf && (
          <div className="space-y-4 lg:col-span-8">
            <div className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm dark:border-stone-800 dark:bg-stone-900">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-stone-200 pb-3 dark:border-stone-800">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white tabular-nums">
                      #{activePerf.order_number}
                    </span>
                    <h2 className="text-lg font-bold text-stone-900 dark:text-stone-100">
                      {activePerf.performer_name}
                    </h2>
                    {existingScore?.is_submitted && (
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
                        {t("submittedBadge")}
                      </span>
                    )}
                    {existingScore && !existingScore.is_submitted && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800 dark:bg-amber-950 dark:text-amber-200">
                        {t("draftBadge")}
                      </span>
                    )}
                  </div>
                  {activePerf.title_or_topic && (
                    <p className="mt-1 text-sm font-medium text-indigo-700 dark:text-indigo-300">
                      “{activePerf.title_or_topic}”
                    </p>
                  )}
                </div>

                {/* Live Total Readout */}
                <div className="rounded-xl bg-indigo-50 px-3.5 py-2 text-right dark:bg-indigo-950/60">
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">
                    {t("totalScoreLabel")}
                  </p>
                  <p className="text-2xl font-extrabold text-indigo-900 tabular-nums dark:text-indigo-100">
                    {liveTotal} <span className="text-sm font-medium text-indigo-500">/ {maxTotal}</span>
                  </p>
                </div>
              </div>

              {activePerf.status === "ABSENT" && (
                <div className="mt-3 rounded-lg bg-stone-100 px-3 py-2 text-xs font-medium text-stone-700 dark:bg-stone-800 dark:text-stone-300">
                  {t("absentPerformerNotice")}
                </div>
              )}

              {/* Criteria Controls */}
              <div className="mt-4 space-y-5">
                {rubricConfig.criteria.map((crit) => {
                  const currentVal = activeDraft.criterion_scores[crit.key];
                  const hasVal = typeof currentVal === "number" && Number.isFinite(currentVal);
                  const quickPills =
                    crit.max_score <= 10
                      ? Array.from({ length: Math.floor(crit.max_score) + 1 }, (_, i) => i)
                      : null;

                  return (
                    <div
                      key={crit.key}
                      className="rounded-xl border border-stone-200 bg-stone-50/70 p-3.5 dark:border-stone-800 dark:bg-stone-950/40"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <p className="text-sm font-bold text-stone-900 dark:text-stone-100">
                            {crit.label}
                          </p>
                          <p className="text-xs text-stone-500">
                            0 – {crit.max_score}
                            {crit.weight !== 1 ? ` × ${crit.weight}` : ""}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            disabled={isLocked}
                            onClick={() =>
                              setCriterionValue(crit.key, crit.max_score, (hasVal ? currentVal : 0) - 0.5)
                            }
                            aria-label={`Decrease ${crit.label}`}
                            className="flex h-12 w-12 items-center justify-center rounded-xl border border-stone-300 bg-white text-lg font-bold text-stone-800 hover:bg-stone-100 disabled:opacity-40 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100"
                          >
                            −
                          </button>
                          <input
                            type="number"
                            step="0.5"
                            min={0}
                            max={crit.max_score}
                            disabled={isLocked}
                            value={hasVal ? currentVal : ""}
                            onChange={(e) => {
                              const parsed = Number.parseFloat(e.target.value);
                              if (!Number.isNaN(parsed)) {
                                setCriterionValue(crit.key, crit.max_score, parsed);
                              }
                            }}
                            className="h-12 w-16 rounded-xl border border-indigo-300 bg-white text-center text-base font-extrabold text-indigo-900 tabular-nums dark:border-indigo-700 dark:bg-stone-900 dark:text-indigo-100"
                          />
                          <button
                            type="button"
                            disabled={isLocked}
                            onClick={() =>
                              setCriterionValue(crit.key, crit.max_score, (hasVal ? currentVal : 0) + 0.5)
                            }
                            aria-label={`Increase ${crit.label}`}
                            className="flex h-12 w-12 items-center justify-center rounded-xl border border-stone-300 bg-white text-lg font-bold text-stone-800 hover:bg-stone-100 disabled:opacity-40 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100"
                          >
                            +
                          </button>
                        </div>
                      </div>

                      {quickPills && (
                        <div className="mt-3 flex flex-wrap gap-1.5">
                          {quickPills.map((num) => {
                            const selected = hasVal && currentVal === num;
                            return (
                              <button
                                key={num}
                                type="button"
                                disabled={isLocked}
                                onClick={() => setCriterionValue(crit.key, crit.max_score, num)}
                                className={`h-12 min-w-12 rounded-lg text-sm font-bold tabular-nums transition ${
                                  selected
                                    ? "bg-indigo-600 text-white shadow-sm"
                                    : "border border-stone-300 bg-white text-stone-700 hover:border-indigo-400 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-200"
                                } disabled:opacity-40`}
                              >
                                {num}
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>

              {/* Private Judge Remarks */}
              <div className="mt-4">
                <label className="mb-1 block text-xs font-semibold text-stone-700 dark:text-stone-300">
                  {t("privateRemarksLabel")}
                </label>
                <textarea
                  rows={2}
                  disabled={isLocked}
                  value={activeDraft.comment}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder={t("privateRemarksPlaceholder")}
                  className="w-full rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900 disabled:opacity-50 dark:border-stone-700 dark:bg-stone-950 dark:text-stone-100"
                />
              </div>

              {errorMsg && (
                <div className="mt-3 rounded-lg bg-rose-50 px-3 py-2 text-base font-semibold text-rose-700 dark:bg-rose-950/60 dark:text-rose-200">
                  {errorMsg}
                </div>
              )}
              {toast && (
                <div className="mt-3 rounded-lg bg-emerald-50 px-3 py-2 text-base font-semibold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-200">
                  {toast}
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Sticky Footer Action Bar */}
      <div className="fixed inset-x-0 bottom-14 z-30 border-t border-stone-200 bg-white/95 px-4 py-3 backdrop-blur md:bottom-0 dark:border-stone-800 dark:bg-stone-950/95">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3">
          <div className="text-xs font-semibold text-stone-600 tabular-nums dark:text-stone-300">
            {t("totalScoreLabel")}:{" "}
            <span className="text-base font-extrabold text-indigo-700 dark:text-indigo-300">
              {liveTotal} / {maxTotal}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={saving || isLocked}
              onClick={() => handleSave(false)}
              className="min-h-12 rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm font-semibold text-stone-800 hover:bg-stone-100 disabled:opacity-40 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100"
            >
              {t("saveDraftBtn")}
            </button>
            <button
              type="button"
              disabled={saving || isLocked}
              onClick={() => handleSave(true)}
              className="min-h-12 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-bold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-40"
            >
              {t("submitScoreBtn")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
