"use client";

import type { AuthSession } from "@moc-community/api-client";
import { Lock, ShieldAlert } from "lucide-react";
import { use, useEffect, useMemo, useRef, useState } from "react";
import { useLocale, useTranslations } from "next-intl";

import { useAuth } from "@/components/domain/auth-provider";
import { JudgeRubricSheet } from "@/components/domain/JudgeRubricSheet";
import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import { plainError } from "@/lib/connection";
import { fetchCategoryJudgeSheet } from "@/lib/events/api";
import { parseRubricConfig } from "@/lib/events/templates";
import {
  localDb,
  type LocalJudgeScoreRecord,
  type LocalOutboxItem,
  type LocalPerformanceRecord,
} from "@/lib/offline/db";
import { dismissRejectedMutation, generateUuidV4 } from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";

interface PageProps {
  params: Promise<{ categoryId: string; locale: string }>;
}

function canOverrideNotLive(session: AuthSession, festivalId?: string | null): boolean {
  if (session.is_global_admin) return true;
  const roles = session.profile?.roles ?? [];
  return roles.some(
    (r) =>
      r.role === "ADMIN" ||
      (r.role === "ORGANIZER" &&
        (!r.scope_festival_id || !festivalId || String(r.scope_festival_id) === String(festivalId))),
  );
}

export default function JudgeCategoryPage({ params }: PageProps) {
  const { categoryId } = use(params);
  const t = useTranslations("cultural");
  const tLive = useTranslations("live");
  const tReq = useTranslations("requests");
  const locale = useLocale();
  const tWork = useTranslations("workFestivals");
  const { session, isLoading: authLoading } = useAuth();
  const { outboxItems, syncNow, refreshLocalState } = useSync();

  const [loading, setLoading] = useState(true);
  const [errorCode, setErrorCode] = useState<"FORBIDDEN" | "NOT_RUBRIC" | "ERROR" | null>(null);
  const [errorDetail, setErrorDetail] = useState<string | null>(null);

  const [festivalId, setFestivalId] = useState<string | null>(null);
  const [isCasual, setIsCasual] = useState(false);
  const [moduleLiveStatus, setModuleLiveStatus] = useState<string | null>(null);
  const [categoryName, setCategoryName] = useState("");
  const [moduleName, setModuleName] = useState("");
  const [festivalTitle, setFestivalTitle] = useState("");
  const [winnersPublished, setWinnersPublished] = useState(false);
  const [templateConfig, setTemplateConfig] = useState<Record<string, unknown>>({});
  const [performances, setPerformances] = useState<LocalPerformanceRecord[]>([]);
  const [scoresByEntryId, setScoresByEntryId] = useState<Record<string, LocalJudgeScoreRecord>>({});
  const [runtimeLockNotice, setRuntimeLockNotice] = useState<string | null>(null);
  const [syncErrorNotice, setSyncErrorNotice] = useState<string | null>(null);
  const [overrideItem, setOverrideItem] = useState<LocalOutboxItem | null>(null);
  const [retrying, setRetrying] = useState(false);
  const pendingPrevScoreRef = useRef<
    Map<string, { entryId: string; scoreId: string; prevScore: LocalJudgeScoreRecord | undefined }>
  >(new Map());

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
          setModuleLiveStatus(localMod.live_status ?? null);
          setFestivalId(localMod.festival_id);
          if (localMod.template_type !== "JUDGE_RUBRIC") {
            setErrorCode("NOT_RUBRIC");
          }
          const localFest = await localDb.festivals.get(localMod.festival_id);
          if (localFest) {
            setFestivalTitle(pickField(locale, localFest, "title"));
            setIsCasual(Boolean(localFest.is_casual_bucket));
          }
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
        if (res.status === 409) {
          const code = String(res.errorBody?.code ?? "");
          const liveSt = String(res.errorBody?.live_status ?? "");
          if (liveSt) setModuleLiveStatus(liveSt);
          if (code === "activity_not_live") {
            setRuntimeLockNotice(
              liveSt === "COMPLETED" ? tLive("activityEnded") : tLive("activityNotLive"),
            );
          }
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
          setModuleLiveStatus(sheet.module.live_status ?? null);
          setFestivalId(sheet.festival.id);
          setIsCasual(Boolean(sheet.festival.is_casual_bucket));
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
          setErrorDetail(plainError(res));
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
  }, [categoryId, authLoading, judgeMemberId, locale, tLive]);

  const entryIds = useMemo(() => new Set(performances.map((p) => p.id)), [performances]);
  const nonLiveMessage =
    moduleLiveStatus === "COMPLETED" ? tLive("activityEnded") : tLive("activityNotLive");

  // Surface Q3:A rejections returned asynchronously by syncNow() inside JudgeRubricSheet
  useEffect(() => {
    const rejected = outboxItems.find(
      (item) =>
        item.entity_type === "JudgeScore" &&
        item.status === "REJECTED" &&
        (item.error_message === "activity_not_live" ||
          item.error_message === "activity_not_live_confirm_override") &&
        entryIds.has(String(item.payload?.entry_id ?? "")),
    );
    if (!rejected) return;
    if (rejected.error_message === "activity_not_live_confirm_override") {
      setOverrideItem(rejected);
    } else {
      setRuntimeLockNotice(nonLiveMessage);
    }
  }, [outboxItems, entryIds, nonLiveMessage]);

  const restoreScoreState = async (
    entryId: string,
    scoreId: string,
    prevScore: LocalJudgeScoreRecord | undefined,
  ) => {
    if (prevScore) {
      await localDb.judge_scores.put(prevScore).catch(() => {});
      setScoresByEntryId((prev) => ({ ...prev, [entryId]: prevScore }));
    } else {
      await localDb.judge_scores.delete(scoreId).catch(() => {});
      setScoresByEntryId((prev) => {
        if (!(entryId in prev)) return prev;
        const next = { ...prev };
        delete next[entryId];
        return next;
      });
    }
  };

  const confirmOverride = async () => {
    const item = overrideItem;
    if (!item) return;
    setRetrying(true);
    setOverrideItem(null);
    setSyncErrorNotice(null);
    const pendingInfo = pendingPrevScoreRef.current.get(item.mutation_id);
    pendingPrevScoreRef.current.delete(item.mutation_id);
    const newMutationId = generateUuidV4();
    try {
      const nowIso = new Date().toISOString();
      const prevMeta = await localDb.sync_meta
        .get(`outbox_prev:${item.mutation_id}`)
        .catch(() => undefined);
      const snapshot = pendingInfo
        ? pendingInfo.prevScore
          ? { existed: true, record: pendingInfo.prevScore }
          : { existed: false }
        : prevMeta?.value;
      await dismissRejectedMutation(item.mutation_id).catch(() => {});
      await localDb.transaction("rw", localDb.sync_outbox, localDb.sync_meta, async () => {
        if (snapshot !== undefined) {
          await localDb.sync_meta.put({
            key: `outbox_prev:${newMutationId}`,
            value: snapshot,
          });
        }
        await localDb.sync_outbox.put({
          ...item,
          mutation_id: newMutationId,
          payload: { ...item.payload, override_not_live: true },
          status: "QUEUED",
          retry_count: 0,
          error_message: undefined,
          created_at: nowIso,
          direct_at: Date.now(),
        });
      });
      await refreshLocalState();
      await syncNow();
      const afterOutbox = await localDb.sync_outbox.get(newMutationId);
      if (afterOutbox?.status === "REJECTED") {
        const code = (afterOutbox.error_message ?? "").trim();
        await dismissRejectedMutation(newMutationId).catch(() => {});
        if (pendingInfo) {
          await restoreScoreState(pendingInfo.entryId, pendingInfo.scoreId, pendingInfo.prevScore);
        } else {
          const entryId = String(item.payload?.entry_id ?? "");
          if (entryId) {
            setScoresByEntryId((prev) => {
              if (!(entryId in prev)) return prev;
              const next = { ...prev };
              delete next[entryId];
              return next;
            });
          }
        }
        if (code === "activity_not_live") {
          setRuntimeLockNotice(nonLiveMessage);
        } else {
          const msg =
            /^[a-z0-9_]+$/i.test(code) && tReq.has(`syncErrorCode.${code}`)
              ? tReq(`syncErrorCode.${code}`)
              : tReq("syncErrorCode.generic");
          setSyncErrorNotice(msg);
        }
        await refreshLocalState();
      }
    } finally {
      setRetrying(false);
    }
  };

  const cancelOverride = async () => {
    const item = overrideItem;
    if (!item) return;
    setOverrideItem(null);
    const pendingInfo = pendingPrevScoreRef.current.get(item.mutation_id);
    pendingPrevScoreRef.current.delete(item.mutation_id);
    await dismissRejectedMutation(item.mutation_id).catch(() => {});
    if (pendingInfo) {
      await restoreScoreState(pendingInfo.entryId, pendingInfo.scoreId, pendingInfo.prevScore);
    }
    await refreshLocalState();
  };

  const rubricConfig = useMemo(() => parseRubricConfig(templateConfig), [templateConfig]);

  if (authLoading || loading) {
    return (
      <div className="mx-auto max-w-5xl px-4 py-8 text-base text-stone-500">...</div>
    );
  }

  if (errorCode === "FORBIDDEN") {
    return (
      <div className="mx-auto max-w-2xl px-4 py-10">
        <div className="rounded-2xl border border-rose-200 bg-rose-50 p-6 text-center dark:border-rose-900 dark:bg-rose-950/40">
          <p className="text-base font-semibold text-rose-800 dark:text-rose-200">
            {t("judgeAccessDenied")}
          </p>
          <Link
            href="/work"
            className="mt-4 inline-flex min-h-12 items-center rounded-lg bg-foreground px-5 text-base font-bold text-background"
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
        <div className="rounded-2xl border border-border bg-secondary p-6 text-center">
          <p className="text-base font-semibold text-foreground">
            {t("notJudgeRubricNotice")}
          </p>
          <Link
            href="/work"
            className="mt-4 inline-flex min-h-12 items-center rounded-lg bg-foreground px-5 text-base font-bold text-background"
          >
            {tWork("backToWork")}
          </Link>
        </div>
      </div>
    );
  }

  if (errorCode === "ERROR") {
    return (
      <div className="mx-auto max-w-2xl px-4 py-10 text-center text-base text-rose-600">
        {errorDetail || "Unable to load Judge Sheet."}
      </div>
    );
  }

  const canOverride = canOverrideNotLive(session, festivalId);
  const nonLive = !isCasual && Boolean(moduleLiveStatus && moduleLiveStatus !== "LIVE");
  const lockedForUser = (nonLive && !canOverride) || Boolean(runtimeLockNotice);

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-4 py-6">
      <div>
        <Link
          href="/work"
          className="inline-flex min-h-12 items-center text-base font-semibold text-foreground hover:underline"
        >
          ← {tWork("backToWork")}
        </Link>
      </div>

      {lockedForUser && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-xl border-2 border-amber-400 bg-amber-50 p-4 text-base font-semibold text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
        >
          <Lock className="mt-0.5 h-5 w-5 shrink-0" />
          <span>{runtimeLockNotice || nonLiveMessage}</span>
        </div>
      )}

      {nonLive && canOverride && !runtimeLockNotice && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50/70 p-4 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-100">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />
          <div>
            <p className="font-bold">{tLive("overrideBadge")}</p>
            <p className="text-base">{nonLiveMessage}</p>
          </div>
        </div>
      )}

      {syncErrorNotice && !lockedForUser && (
        <div
          role="alert"
          className="rounded-xl border border-rose-300 bg-rose-50 p-4 text-base font-semibold text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100"
        >
          {syncErrorNotice}
        </div>
      )}

      <JudgeRubricSheet
        categoryId={categoryId}
        categoryName={categoryName}
        moduleName={moduleName}
        festivalTitle={festivalTitle}
        winnersPublished={winnersPublished}
        locked={lockedForUser}
        rubricConfig={rubricConfig}
        judgeMemberId={judgeMemberId}
        judgeName={judgeName}
        performances={performances}
        scoresByEntryId={scoresByEntryId}
        onScoreSaved={(saved) =>
          setScoresByEntryId((prev) => ({ ...prev, [saved.entry_id]: saved }))
        }
        onScoreRemoved={(entryId) =>
          setScoresByEntryId((prev) => {
            if (!(entryId in prev)) return prev;
            const next = { ...prev };
            delete next[entryId];
            return next;
          })
        }
        onSyncRejected={({ entryId, scoreId, mutationId, errorCode, prevScore }) => {
          if (errorCode === "activity_not_live_confirm_override") {
            pendingPrevScoreRef.current.set(mutationId, { entryId, scoreId, prevScore });
          } else if (errorCode === "activity_not_live") {
            setRuntimeLockNotice(nonLiveMessage);
          }
        }}
      />

      {overrideItem && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-[1px]"
          role="dialog"
          aria-modal="true"
          aria-labelledby="override-judge-title"
        >
          <div className="w-full max-w-md space-y-4 rounded-2xl border border-border bg-card p-6 shadow-xl">
            <h2 id="override-judge-title" className="text-xl font-extrabold text-foreground">
              {tLive("overrideConfirmTitle")}
            </h2>
            <p className="text-base text-muted-foreground">{tLive("overrideConfirmBody")}</p>
            <div className="flex flex-col gap-2 sm:flex-row-reverse">
              <button
                type="button"
                disabled={retrying}
                onClick={() => void confirmOverride()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground hover:opacity-95 disabled:opacity-50"
              >
                {tLive("overrideConfirmAction")}
              </button>
              <button
                type="button"
                disabled={retrying}
                onClick={() => void cancelOverride()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border bg-background px-4 text-base font-semibold hover:bg-muted disabled:opacity-50"
              >
                {tLive("overrideCancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
