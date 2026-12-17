"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import type { CategoryCulturalResults } from "@moc-community/api-client";
import {
  fetchCategoryCulturalResults,
  publishCategoryWinnersApi,
  unpublishCategoryWinnersApi,
} from "@/lib/events/api";

interface Props {
  categoryId: string;
  onPublishedChange?: () => Promise<void> | void;
}

export function CulturalResultsPanel({ categoryId, onPublishedChange }: Props) {
  const t = useTranslations("cultural");
  const [results, setResults] = useState<CategoryCulturalResults | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [rankEdits, setRankEdits] = useState<
    Record<string, { final_rank: string; award_label: string }>
  >({});

  const load = async () => {
    setLoading(true);
    const res = await fetchCategoryCulturalResults(categoryId);
    if (res.ok && res.data) {
      setResults(res.data);
      const initial: Record<string, { final_rank: string; award_label: string }> = {};
      for (const row of res.data.entries) {
        const rank = row.performance.final_rank ?? row.suggested_rank ?? null;
        initial[row.performance.id] = {
          final_rank: rank != null ? String(rank) : "",
          award_label: row.performance.award_label ?? "",
        };
      }
      setRankEdits(initial);
    }
    setLoading(false);
  };

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [categoryId]);

  const handlePublish = async () => {
    if (!results) return;
    setBusy(true);
    setNotice(null);
    const rankings = results.entries.map((row) => {
      const edit = rankEdits[row.performance.id];
      const parsedRank =
        edit && edit.final_rank.trim() !== "" ? Number.parseInt(edit.final_rank, 10) : null;
      return {
        entry_id: row.performance.id,
        final_rank: Number.isNaN(parsedRank) ? null : parsedRank,
        award_label: edit?.award_label ?? "",
      };
    });
    const res = await publishCategoryWinnersApi(categoryId, rankings);
    setBusy(false);
    if (res.ok && res.data) {
      setResults(res.data);
      setNotice(t("winnersPublishedToast"));
      await onPublishedChange?.();
    } else if (res.error) {
      setNotice(res.error);
    }
  };

  const handleReopen = async () => {
    setBusy(true);
    setNotice(null);
    const res = await unpublishCategoryWinnersApi(categoryId);
    setBusy(false);
    if (res.ok) {
      setNotice(t("judgingReopenedToast"));
      await load();
      await onPublishedChange?.();
    } else if (res.error) {
      setNotice(res.error);
    }
  };

  if (loading) {
    return (
      <div className="rounded-xl border border-indigo-200 bg-white p-4 text-sm text-stone-500 dark:border-indigo-900 dark:bg-stone-900">
        ...
      </div>
    );
  }

  if (!results) return null;

  return (
    <div className="space-y-4 rounded-xl border border-indigo-200 bg-white p-4 dark:border-indigo-900/60 dark:bg-stone-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h4 className="text-base font-bold text-stone-900 dark:text-stone-100">
            {t("resultsTitle")}
          </h4>
          <p className="text-xs text-stone-500">
            {t("assignedJudgesLabel", { count: results.assigned_judges_count })}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {results.winners_published && (
            <span className="rounded-full bg-emerald-100 px-2.5 py-1 text-xs font-bold text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
              ✓ {t("winnersPublishedBadge")}
            </span>
          )}
          {results.winners_published ? (
            <button
              type="button"
              disabled={busy}
              onClick={handleReopen}
              className="rounded-lg border border-amber-400 bg-amber-50 px-3 py-1.5 text-xs font-bold text-amber-900 hover:bg-amber-100 disabled:opacity-50 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200"
            >
              {t("reopenJudgingBtn")}
            </button>
          ) : null}
          <button
            type="button"
            disabled={busy || results.entries.length === 0}
            onClick={handlePublish}
            className="rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-bold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            {t("publishWinnersBtn")}
          </button>
        </div>
      </div>

      {notice && (
        <div className="rounded-lg bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-200">
          {notice}
        </div>
      )}

      {results.entries.length === 0 ? (
        <p className="text-sm text-stone-500">{t("emptyLineup")}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead>
              <tr className="border-b border-stone-200 text-xs uppercase text-stone-500 dark:border-stone-800">
                <th className="py-2 pr-2">#</th>
                <th className="py-2 pr-2">{t("lineupTitle")}</th>
                <th className="py-2 pr-2">{t("computedMeanLabel")}</th>
                <th className="py-2 pr-2">{t("suggestedRankLabel")}</th>
                <th className="py-2 pr-2">{t("finalRankLabel")}</th>
                <th className="py-2 pr-2">{t("awardLabelPlaceholder")}</th>
                <th className="py-2 text-right">{t("showBreakdownBtn")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100 dark:divide-stone-800">
              {results.entries.map((row) => {
                const perf = row.performance;
                const edit = rankEdits[perf.id] ?? { final_rank: "", award_label: "" };
                const isExpanded = expandedId === perf.id;

                return (
                  <tr key={perf.id} className="align-top">
                    <td className="py-2.5 pr-2 font-bold text-indigo-600 tabular-nums">
                      #{perf.order_number}
                    </td>
                    <td className="py-2.5 pr-2">
                      <p className="font-semibold text-stone-900 dark:text-stone-100">
                        {perf.performer_name}
                      </p>
                      {perf.title_or_topic && (
                        <p className="text-xs text-stone-500">{perf.title_or_topic}</p>
                      )}
                      <p className="mt-0.5 text-[11px] text-stone-500">
                        {t("submittedJudgesLabel", { submitted: row.submitted_judges_count })}
                        {row.draft_judges_count > 0
                          ? ` · ${t("draftJudgesLabel", { drafts: row.draft_judges_count })}`
                          : ""}
                      </p>
                      {isExpanded && row.judge_scores.length > 0 && (
                        <div className="mt-2 space-y-1.5 rounded-lg bg-stone-50 p-2 text-xs dark:bg-stone-950">
                          {row.judge_scores.map((js) => (
                            <div
                              key={js.id}
                              className="flex flex-wrap items-center justify-between gap-2 border-b border-stone-200 pb-1 last:border-b-0 last:pb-0 dark:border-stone-800"
                            >
                              <div>
                                <span className="font-semibold text-stone-800 dark:text-stone-200">
                                  {js.judge_name}
                                </span>{" "}
                                <span className="text-[11px] text-stone-500">
                                  ({js.is_submitted ? t("submittedBadge") : t("draftBadge")})
                                </span>
                                {js.comment && (
                                  <p className="text-[11px] italic text-stone-500">
                                    “{js.comment}”
                                  </p>
                                )}
                              </div>
                              <span className="font-bold text-indigo-700 tabular-nums dark:text-indigo-300">
                                {js.total_score}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="py-2.5 pr-2 font-extrabold text-stone-900 tabular-nums dark:text-stone-100">
                      {row.computed_total_score != null ? row.computed_total_score.toFixed(2) : "—"}
                    </td>
                    <td className="py-2.5 pr-2 tabular-nums">
                      {row.suggested_rank != null ? `#${row.suggested_rank}` : "—"}
                      {row.is_tied && (
                        <span className="ml-1.5 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-900 dark:bg-amber-950 dark:text-amber-200">
                          {t("tieBadge")}
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 pr-2">
                      <input
                        type="number"
                        min={1}
                        max={500}
                        value={edit.final_rank}
                        onChange={(e) =>
                          setRankEdits((prev) => ({
                            ...prev,
                            [perf.id]: { ...edit, final_rank: e.target.value },
                          }))
                        }
                        className="w-16 rounded-lg border border-stone-300 bg-white px-2 py-1 text-center text-sm font-bold tabular-nums dark:border-stone-700 dark:bg-stone-950"
                      />
                    </td>
                    <td className="py-2.5 pr-2">
                      <input
                        type="text"
                        value={edit.award_label}
                        onChange={(e) =>
                          setRankEdits((prev) => ({
                            ...prev,
                            [perf.id]: { ...edit, award_label: e.target.value },
                          }))
                        }
                        placeholder="1st Prize"
                        className="w-40 rounded-lg border border-stone-300 bg-white px-2 py-1 text-xs dark:border-stone-700 dark:bg-stone-950"
                      />
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => setExpandedId(isExpanded ? null : perf.id)}
                        className="rounded border border-indigo-200 px-2 py-1 text-xs font-semibold text-indigo-700 hover:bg-indigo-50 dark:border-indigo-800 dark:text-indigo-300"
                      >
                        {isExpanded ? t("hideBreakdownBtn") : t("showBreakdownBtn")}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
