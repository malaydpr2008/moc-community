"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import type { PerformanceEntry } from "@moc-community/api-client";
import {
  deletePerformanceEntryApi,
  populateCategoryLineupApi,
  updatePerformanceEntryApi,
} from "@/lib/events/api";
import { enqueuePerformanceMutation } from "@/lib/offline/sync-client";
import { useSync } from "@/components/domain/sync-provider";

interface Props {
  categoryId: string;
  templateType: string;
  performances: PerformanceEntry[];
  onChanged: () => Promise<void> | void;
}

const STAGE_STATUSES = ["SCHEDULED", "PERFORMING", "COMPLETED", "ABSENT"] as const;

export function CulturalLineupManager({
  categoryId,
  templateType,
  performances,
  onChanged,
}: Props) {
  const t = useTranslations("cultural");
  const { syncNow, refreshLocalState } = useSync();
  const [busyId, setBusyId] = useState<string | null>(null);
  const [populating, setPopulating] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<
    Record<
      string,
      {
        title_or_topic: string;
        order_number: number;
        status: string;
        award_label: string;
        remarks: string;
      }
    >
  >({});

  const getDraft = (p: PerformanceEntry) =>
    drafts[p.id] ?? {
      title_or_topic: p.title_or_topic ?? "",
      order_number: p.order_number ?? 1,
      status: p.status ?? "SCHEDULED",
      award_label: p.award_label ?? "",
      remarks: p.remarks ?? "",
    };

  const setDraftField = (
    p: PerformanceEntry,
    field: "title_or_topic" | "order_number" | "status" | "award_label" | "remarks",
    value: string | number,
  ) => {
    const cur = getDraft(p);
    setDrafts((prev) => ({
      ...prev,
      [p.id]: { ...cur, [field]: value },
    }));
  };

  const handlePopulate = async () => {
    setPopulating(true);
    setNotice(null);
    const res = await populateCategoryLineupApi(categoryId);
    setPopulating(false);
    if (res.ok && res.data) {
      setNotice(t("lineupPopulated", { count: res.data.created_count }));
      await onChanged();
    } else if (res.error) {
      setNotice(res.error);
    }
  };

  const handleSaveEntry = async (p: PerformanceEntry) => {
    const d = getDraft(p);
    setBusyId(p.id);
    setNotice(null);

    const isOnline = typeof navigator === "undefined" ? true : navigator.onLine;
    if (!isOnline) {
      await enqueuePerformanceMutation({
        entryId: p.id,
        baseVersion: p.version ?? 1,
        payload: {
          title_or_topic: d.title_or_topic,
          order_number: d.order_number,
          status: d.status,
          award_label: d.award_label,
          remarks: d.remarks,
        },
        localRecord: {
          id: p.id,
          category_id: categoryId,
          registration_id: p.registration_id,
          performer_name: p.performer_name,
          performer_age_group: p.performer_age_group,
          performer_avatar_url: p.performer_avatar_url,
          is_group: p.is_group,
          title_or_topic: d.title_or_topic,
          order_number: d.order_number,
          status: d.status,
          computed_total_score: p.computed_total_score,
          final_rank: p.final_rank,
          award_label: d.award_label,
          remarks: d.remarks,
          version: p.version ?? 1,
        },
        summary: `#${d.order_number} ${p.performer_name}`,
      });
      await refreshLocalState();
      setNotice(t("savedLocallyToast"));
      setBusyId(null);
      return;
    }

    const res = await updatePerformanceEntryApi(p.id, {
      title_or_topic: d.title_or_topic,
      order_number: d.order_number,
      status: d.status,
      award_label: d.award_label,
      remarks: d.remarks,
    });
    if (!res.ok) {
      // Fallback to offline queue if network dropped mid-request
      await enqueuePerformanceMutation({
        entryId: p.id,
        baseVersion: p.version ?? 1,
        payload: {
          title_or_topic: d.title_or_topic,
          order_number: d.order_number,
          status: d.status,
          award_label: d.award_label,
          remarks: d.remarks,
        },
        localRecord: {
          id: p.id,
          category_id: categoryId,
          registration_id: p.registration_id,
          performer_name: p.performer_name,
          performer_age_group: p.performer_age_group,
          performer_avatar_url: p.performer_avatar_url,
          is_group: p.is_group,
          title_or_topic: d.title_or_topic,
          order_number: d.order_number,
          status: d.status,
          award_label: d.award_label,
          remarks: d.remarks,
          version: p.version ?? 1,
        },
        summary: `#${d.order_number} ${p.performer_name}`,
      });
      await refreshLocalState();
      setNotice(t("savedLocallyToast"));
    } else {
      await syncNow().catch(() => {});
      await onChanged();
    }
    setBusyId(null);
  };

  const handleSwapOrder = async (index: number, delta: -1 | 1) => {
    const targetIdx = index + delta;
    if (targetIdx < 0 || targetIdx >= performances.length) return;
    const a = performances[index];
    const b = performances[targetIdx];
    setBusyId(a.id);
    await Promise.all([
      updatePerformanceEntryApi(a.id, { order_number: b.order_number }),
      updatePerformanceEntryApi(b.id, { order_number: a.order_number }),
    ]);
    await onChanged();
    setBusyId(null);
  };

  const handleDelete = async (entryId: string) => {
    setBusyId(entryId);
    const res = await deletePerformanceEntryApi(entryId);
    if (res.ok) {
      await onChanged();
    }
    setBusyId(null);
  };

  const statusLabel = (s: string) => {
    if (s === "PERFORMING") return t("statusPerforming");
    if (s === "COMPLETED") return t("statusCompleted");
    if (s === "ABSENT") return t("statusAbsent");
    return t("statusScheduled");
  };

  return (
    <div className="space-y-4 rounded-xl border border-indigo-200 bg-white p-4 dark:border-indigo-900/60 dark:bg-stone-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h4 className="text-base font-bold text-stone-900 dark:text-stone-100">
            {t("lineupTitle")}
          </h4>
          <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-semibold text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200">
            {templateType === "PARTICIPATION" ? t("participationBadge") : t("rubricBadge")}
          </span>
        </div>
        <button
          type="button"
          onClick={handlePopulate}
          disabled={populating}
          className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {t("populateLineupBtn")}
        </button>
      </div>

      {notice && (
        <div className="rounded-lg bg-indigo-50 px-3 py-2 text-xs font-medium text-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-200">
          {notice}
        </div>
      )}

      {performances.length === 0 ? (
        <p className="rounded-lg border border-dashed border-stone-300 p-4 text-sm text-stone-500 dark:border-stone-700 dark:text-stone-400">
          {t("emptyLineup")}
        </p>
      ) : (
        <div className="space-y-3">
          {performances.map((p, idx) => {
            const d = getDraft(p);
            const isBusy = busyId === p.id;
            return (
              <div
                key={p.id}
                className="rounded-lg border border-stone-200 bg-stone-50/70 p-3 dark:border-stone-800 dark:bg-stone-950/50"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 pb-2">
                  <div className="flex items-center gap-2">
                    <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white tabular-nums">
                      #{d.order_number}
                    </span>
                    <div>
                      <p className="text-sm font-semibold text-stone-900 dark:text-stone-100">
                        {p.performer_name}
                      </p>
                      {p.performer_age_group && (
                        <p className="text-xs text-stone-500">{p.performer_age_group}</p>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      disabled={idx === 0 || isBusy}
                      onClick={() => handleSwapOrder(idx, -1)}
                      className="rounded border border-stone-300 px-2 py-1 text-xs font-medium text-stone-700 hover:bg-stone-100 disabled:opacity-40 dark:border-stone-700 dark:text-stone-300"
                    >
                      ↑ {t("moveUp")}
                    </button>
                    <button
                      type="button"
                      disabled={idx === performances.length - 1 || isBusy}
                      onClick={() => handleSwapOrder(idx, 1)}
                      className="rounded border border-stone-300 px-2 py-1 text-xs font-medium text-stone-700 hover:bg-stone-100 disabled:opacity-40 dark:border-stone-700 dark:text-stone-300"
                    >
                      ↓ {t("moveDown")}
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2 md:grid-cols-12">
                  <input
                    type="text"
                    value={d.title_or_topic}
                    onChange={(e) => setDraftField(p, "title_or_topic", e.target.value)}
                    placeholder={t("titleOrTopicPlaceholder")}
                    className="rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-sm md:col-span-4 dark:border-stone-700 dark:bg-stone-900"
                  />
                  <select
                    value={d.status}
                    onChange={(e) => setDraftField(p, "status", e.target.value)}
                    className="rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-sm md:col-span-2 dark:border-stone-700 dark:bg-stone-900"
                  >
                    {STAGE_STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {statusLabel(st)}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={d.award_label}
                    onChange={(e) => setDraftField(p, "award_label", e.target.value)}
                    placeholder={t("awardLabelPlaceholder")}
                    className="rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-sm md:col-span-3 dark:border-stone-700 dark:bg-stone-900"
                  />
                  <div className="flex items-center gap-1.5 md:col-span-3">
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => handleSaveEntry(p)}
                      className="flex-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      {t("saveEntryBtn")}
                    </button>
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => handleDelete(p.id)}
                      className="rounded-lg border border-rose-300 px-2.5 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-50 disabled:opacity-50 dark:border-rose-900 dark:text-rose-300"
                    >
                      {t("deleteEntryBtn")}
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
