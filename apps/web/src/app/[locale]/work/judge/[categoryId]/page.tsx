"use client";

import { use, useEffect, useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/routing";
import { useAuth } from "@/components/domain/auth-provider";
import { JudgeRubricSheet } from "@/components/domain/JudgeRubricSheet";
import { fetchCategoryJudgeSheet } from "@/lib/events/api";
import { parseRubricConfig } from "@/lib/events/templates";
import {
  localDb,
  type LocalJudgeScoreRecord,
  type LocalPerformanceRecord,
} from "@/lib/offline/db";
import { pickField } from "@/lib/pick";

interface PageProps {
  params: Promise<{ categoryId: string; locale: string }>;
}

export default function JudgeCategoryPage({ params }: PageProps) {
  const { categoryId } = use(params);
  const t = useTranslations("cultural");
  const locale = useLocale();
  const tWork = useTranslations("workFestivals");
  const { session, isLoading: authLoading } = useAuth();

  const [loading, setLoading] = useState(true);
  const [errorCode, setErrorCode] = useState<"FORBIDDEN" | "NOT_RUBRIC" | "ERROR" | null>(null);
  const [errorDetail, setErrorDetail] = useState<string | null>(null);

  const [categoryName, setCategoryName] = useState("");
  const [moduleName, setModuleName] = useState("");
  const [festivalTitle, setFestivalTitle] = useState("");
  const [winnersPublished, setWinnersPublished] = useState(false);
  const [templateConfig, setTemplateConfig] = useState<Record<string, unknown>>({});
  const [performances, setPerformances] = useState<LocalPerformanceRecord[]>([]);
  const [scoresByEntryId, setScoresByEntryId] = useState<Record<string, LocalJudgeScoreRecord>>({});

  const judgeMemberId = session?.profile?.id ?? "";
  const judgeName = session?.profile?.full_name ?? "";

  useEffect(() => {
    let active = true;
    const loadFromDexieAndNetwork = async () => {
      // 1. Load instantly from Dexie for offline-first resilience
      const localCat = await localDb.categories.get(categoryId);
      if (localCat && active) {
        setCategoryName(pickField(locale, localCat, "name"));
        setWinnersPublished(Boolean(localCat.winners_published));
        const localMod = await localDb.modules.get(localCat.module_id);
        if (localMod) {
          setModuleName(pickField(locale, localMod, "name"));
          setTemplateConfig(localMod.template_config || {});
          if (localMod.template_type !== "JUDGE_RUBRIC") {
            setErrorCode("NOT_RUBRIC");
          }
          const localFest = await localDb.festivals.get(localMod.festival_id);
          if (localFest) setFestivalTitle(pickField(locale, localFest, "title"));
        }
        const localPerfs = await localDb.performances
          .where("category_id")
          .equals(categoryId)
          .sortBy("order_number");
        setPerformances(localPerfs);

        if (judgeMemberId) {
          const localScores = await localDb.judge_scores
            .where("category_id")
            .equals(categoryId)
            .filter((s) => s.judge_member_id === judgeMemberId)
            .toArray();
          const map: Record<string, LocalJudgeScoreRecord> = {};
          for (const s of localScores) {
            map[s.entry_id] = s;
          }
          setScoresByEntryId(map);
        }
        setLoading(false);
      }

      // 2. Refresh from server when online
      if (typeof navigator === "undefined" || navigator.onLine) {
        const res = await fetchCategoryJudgeSheet(categoryId);
        if (!active) return;
        if (res.status === 403) {
          setErrorCode("FORBIDDEN");
          setLoading(false);
          return;
        }
        if (res.status === 400) {
          setErrorCode("NOT_RUBRIC");
          setErrorDetail(res.error);
          setLoading(false);
          return;
        }
        if (res.ok && res.data) {
          const sheet = res.data;
          setErrorCode(null);
          setCategoryName(pickField(locale, sheet.category, "name"));
          setWinnersPublished(Boolean(sheet.category.winners_published));
          setModuleName(pickField(locale, sheet.module, "name"));
          setTemplateConfig((sheet.module.template_config as Record<string, unknown>) || {});
          setFestivalTitle(pickField(locale, sheet.festival, "title"));

          const perfList = (sheet.performances || []) as unknown as LocalPerformanceRecord[];
          setPerformances(perfList);

          // Merge server scores while preserving any unsynced local scores in Dexie
          const outboxIds = new Set(
            (
              await localDb.sync_outbox
                .where("status")
                .anyOf("QUEUED", "RETRYING")
                .filter((i) => i.entity_type === "JudgeScore")
                .toArray()
            ).map((i) => i.entity_id),
          );
          const mergedMap: Record<string, LocalJudgeScoreRecord> = {};
          const serverScores = (sheet.my_scores || []) as unknown as LocalJudgeScoreRecord[];
          for (const s of serverScores) {
            if (!outboxIds.has(s.id)) {
              mergedMap[s.entry_id] = s;
            }
          }
          if (judgeMemberId) {
            const localScores = await localDb.judge_scores
              .where("category_id")
              .equals(categoryId)
              .filter((s) => s.judge_member_id === judgeMemberId)
              .toArray();
            for (const ls of localScores) {
              if (outboxIds.has(ls.id) || !mergedMap[ls.entry_id]) {
                mergedMap[ls.entry_id] = ls;
              }
            }
          }
          setScoresByEntryId(mergedMap);

          // Persist fresh sheet to Dexie for offline reload
          await localDb.transaction(
            "rw",
            [
              localDb.festivals,
              localDb.modules,
              localDb.categories,
              localDb.performances,
              localDb.judge_scores,
            ],
            async () => {
              await localDb.festivals.put(sheet.festival as never);
              await localDb.modules.put(sheet.module as never);
              await localDb.categories.put(sheet.category as never);
              if (perfList.length) await localDb.performances.bulkPut(perfList);
              const toPut = Object.values(mergedMap);
              if (toPut.length) await localDb.judge_scores.bulkPut(toPut);
            },
          );
        } else if (!localCat) {
          setErrorCode("ERROR");
          setErrorDetail(res.error);
        }
      }

      if (active) setLoading(false);
    };

    if (!authLoading) {
      void loadFromDexieAndNetwork();
    }
    return () => {
      active = false;
    };
  }, [categoryId, authLoading, judgeMemberId, locale]);

  const rubricConfig = useMemo(() => parseRubricConfig(templateConfig), [templateConfig]);

  if (authLoading || loading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8 text-sm text-stone-500">...</div>
    );
  }

  if (errorCode === "FORBIDDEN") {
    return (
      <div className="mx-auto max-w-2xl px-4 py-10">
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-center dark:border-rose-900 dark:bg-rose-950/40">
          <p className="text-sm font-semibold text-rose-800 dark:text-rose-200">
            {t("judgeAccessDenied")}
          </p>
          <Link
            href="/work"
            className="mt-4 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-xs font-bold text-white"
          >
            {tWork("backToWork")}
          </Link>
        </div>
      </div>
    );
  }

  if (errorCode === "NOT_RUBRIC") {
    return (
      <div className="mx-auto max-w-2xl px-4 py-10">
        <div className="rounded-2xl border border-indigo-200 bg-indigo-50 p-6 text-center dark:border-indigo-900 dark:bg-indigo-950/40">
          <p className="text-sm font-semibold text-indigo-900 dark:text-indigo-200">
            {t("notJudgeRubricNotice")}
          </p>
          <Link
            href="/work"
            className="mt-4 inline-block rounded-lg bg-indigo-600 px-4 py-2 text-xs font-bold text-white"
          >
            {tWork("backToWork")}
          </Link>
        </div>
      </div>
    );
  }

  if (errorCode === "ERROR") {
    return (
      <div className="mx-auto max-w-2xl px-4 py-10 text-center text-sm text-rose-600">
        {errorDetail || "Unable to load Judge Sheet."}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-6">
      <div className="mb-4">
        <Link
          href="/work"
          className="text-xs font-semibold text-indigo-700 hover:underline dark:text-indigo-300"
        >
          ← {tWork("backToWork")}
        </Link>
      </div>

      <JudgeRubricSheet
        categoryId={categoryId}
        categoryName={categoryName}
        moduleName={moduleName}
        festivalTitle={festivalTitle}
        winnersPublished={winnersPublished}
        rubricConfig={rubricConfig}
        judgeMemberId={judgeMemberId}
        judgeName={judgeName}
        performances={performances}
        scoresByEntryId={scoresByEntryId}
        onScoreSaved={(saved) =>
          setScoresByEntryId((prev) => ({ ...prev, [saved.entry_id]: saved }))
        }
      />
    </div>
  );
}
