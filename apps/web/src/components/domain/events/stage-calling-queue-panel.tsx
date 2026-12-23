"use client";

import type { CallingQueueConfig } from "@moc-community/api-client";
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  CheckCircle2,
  Clock,
  Lock,
  Play,
  Printer,
  RotateCcw,
  ShieldAlert,
  Unlock,
  UserX,
  WifiOff,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import {
  bringEntriesToStage,
  configureCategoryCallingQueue,
  fetchCategoryDetail,
  fetchCategoryPerformances,
} from "@/lib/events/api";
import { syncRejectionReply } from "@/lib/events/reply-code";
import { localDb, type LocalPerformanceRecord } from "@/lib/offline/db";
import {
  enqueuePerformanceStageStatus,
  runSyncNow,
  type PerformanceStageStatusValue,
} from "@/lib/offline/sync-client";
import { pick } from "@/lib/pick";
import { LoadingBox } from "@/components/ui/loading-box";

export interface StageCallingQueuePanelProps {
  categoryId: string;
  mode?: "setup" | "backstage" | "auto";
  canManage?: boolean;
  /** Changes the order and nothing else of the list (spec 055). */
  canOrder?: boolean;
  backHref?: string;
  backLabel?: string;
}

function toDatetimeLocalValue(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function fromDatetimeLocalValue(localStr: string): string | null {
  const trimmed = localStr.trim();
  if (!trimmed) return null;
  const date = new Date(trimmed);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString();
}

function formatSessionStart(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

/**
 * Spec 030 US3: Organizer setup & offline-first backstage runner for locked Stage Calling Queues.
 * - Organizer setup (`canManage`): reorder slots up/down, set session start time, optional
 *   staff-only planning duration (1..180), stage label (EN/HI), Lock & Publish, Print Anchor Cue Sheet.
 * - Backstage runner (Organizers & scoped Scorers): one-tap Up Next / On Stage / Done / Absent
 *   buttons (>= 48 px) that save offline-first via `PerformanceEntry` outbox mutations.
 */
export function StageCallingQueuePanel({
  categoryId,
  mode = "auto",
  canManage = false,
  canOrder = false,
  backHref,
  backLabel,
}: StageCallingQueuePanelProps) {
  const t = useTranslations("callingQueue");
  const maySetUp = canManage || canOrder;
  const onlyOrder = canOrder && !canManage;
  const replyError = useReplyError();
  const locale = useLocale();

  const [loading, setLoading] = useState(true);
  const [accessDenied, setAccessDenied] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [isOffline, setIsOffline] = useState(
    typeof navigator !== "undefined" ? !navigator.onLine : false,
  );
  const [hasQueuedMutations, setHasQueuedMutations] = useState(false);

  const [festivalSlug, setFestivalSlug] = useState("");
  const [moduleName, setModuleName] = useState("");
  const [categoryName, setCategoryName] = useState("");
  const [performances, setPerformances] = useState<LocalPerformanceRecord[]>([]);

  // Calling queue config state
  const [isLocked, setIsLocked] = useState(false);
  const [sessionStartsAt, setSessionStartsAt] = useState("");
  const [slotDuration, setSlotDuration] = useState("");
  const [stageLabelEn, setStageLabelEn] = useState("");
  const [stageLabelHi, setStageLabelHi] = useState("");
  const [waiting, setWaiting] = useState(0);
  const [autoCompleteCurrent, setAutoCompleteCurrent] = useState(true);

  const [activeMode, setActiveMode] = useState<"setup" | "backstage">(() => {
    if (mode === "setup") return maySetUp ? "setup" : "backstage";
    if (mode === "backstage") return "backstage";
    return canManage ? "setup" : "backstage";
  });

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (mode === "setup" && maySetUp) setActiveMode("setup");
    else if (mode === "backstage" || !maySetUp) setActiveMode("backstage");
  }, [maySetUp, mode]);

  useEffect(() => {
    const updateOnline = () => setIsOffline(!navigator.onLine);
    window.addEventListener("online", updateOnline);
    window.addEventListener("offline", updateOnline);
    return () => {
      window.removeEventListener("online", updateOnline);
      window.removeEventListener("offline", updateOnline);
    };
  }, []);

  // A ref, not a dependency: otherwise every loaded list would start the next load, without end.
  const shown = useRef(performances);
  useEffect(() => {
    shown.current = performances;
  }, [performances]);

  const refreshPendingCount = useCallback(async (perfIds?: string[]) => {
    try {
      const idSet = new Set(perfIds ?? shown.current.map((p) => p.id));
      const count = await localDb.sync_outbox
        .where("status")
        .anyOf("QUEUED", "RETRYING")
        .filter((i) => i.entity_type === "PerformanceEntry" && idSet.has(i.entity_id))
        .count();
      setHasQueuedMutations(count > 0);
      return count;
    } catch {
      return 0;
    }
  }, []);

  const sortByOrder = (rows: LocalPerformanceRecord[]) =>
    [...rows].sort((a, b) => a.order_number - b.order_number);

  const loadLocal = useCallback(async () => {
    try {
      const [localCat, localPerfs] = await Promise.all([
        localDb.categories.get(categoryId),
        localDb.performances.where("category_id").equals(categoryId).toArray(),
      ]);
      if (localCat) {
        setCategoryName(pick(locale, localCat.name, localCat.name_hi));
        setIsLocked(Boolean(localCat.calling_queue_locked));
        setSessionStartsAt(toDatetimeLocalValue(localCat.calling_session_starts_at));
        setSlotDuration(
          typeof localCat.calling_slot_duration_minutes === "number"
            ? String(localCat.calling_slot_duration_minutes)
            : "",
        );
        setStageLabelEn(localCat.calling_stage_label ?? "");
        setStageLabelHi(localCat.calling_stage_label_hi ?? "");

        const mod = await localDb.modules.get(localCat.module_id);
        if (mod) {
          setModuleName(pick(locale, mod.name, mod.name_hi));
          const fest = await localDb.festivals.get(mod.festival_id);
          if (fest?.slug) setFestivalSlug(fest.slug);
        }
      }
      const sorted = sortByOrder(localPerfs);
      if (sorted.length > 0) setPerformances(sorted);
      return { hadLocalCat: Boolean(localCat), perfIds: sorted.map((p) => p.id) };
    } catch {
      return { hadLocalCat: false, perfIds: [] as string[] };
    }
  }, [categoryId, locale]);

  const loadData = useCallback(async () => {
    setError(null);
    const localState = await loadLocal();
    const onlineNow = typeof navigator === "undefined" ? true : navigator.onLine;
    setIsOffline(!onlineNow);
    if (!onlineNow) {
      setNotFound(!localState.hadLocalCat);
      await refreshPendingCount(localState.perfIds);
      setLoading(false);
      return;
    }

    // Whoever keeps the order gets everybody who is entered onto the list by opening the page.
    const everybody = async () => {
      if (!maySetUp) return null;
      const res = await orOffline(bringEntriesToStage(categoryId));
      if (res.ok && res.data) {
        setWaiting(res.data.waiting);
        return { ...res, data: res.data.performances };
      }
      return null; // For example, an organizer of another event: the plain list still opens.
    };
    const [detailRes, perfRes] = await Promise.all([
      orOffline(fetchCategoryDetail(categoryId)),
      everybody().then((res) => res ?? orOffline(fetchCategoryPerformances(categoryId))),
    ]);
    if (detailRes.status === 0 || perfRes.status === 0) {
      // The phone has signal but the site cannot be reached (for example a power cut at the
      // server): keep working from the copy saved on this device.
      setIsOffline(true);
      setNotFound(!localState.hadLocalCat);
      await refreshPendingCount(localState.perfIds);
      setLoading(false);
      return;
    }

    if (detailRes.status === 404) {
      setNotFound(true);
      setLoading(false);
      return;
    }
    if (perfRes.status === 401 || perfRes.status === 403) {
      setAccessDenied(true);
      setLoading(false);
      return;
    }

    setNotFound(false);
    if (detailRes.ok && detailRes.data) {
      const cat = detailRes.data as unknown as Record<string, unknown>;
      setCategoryName(
        pick(
          locale,
          typeof cat.name === "string" ? cat.name : "",
          typeof cat.name_hi === "string" ? cat.name_hi : "",
        ),
      );
      setIsLocked(Boolean(cat.calling_queue_locked));
      setSessionStartsAt(
        toDatetimeLocalValue(
          typeof cat.calling_session_starts_at === "string"
            ? cat.calling_session_starts_at
            : null,
        ),
      );
      setSlotDuration(
        typeof cat.calling_slot_duration_minutes === "number"
          ? String(cat.calling_slot_duration_minutes)
          : "",
      );
      setStageLabelEn(
        typeof cat.calling_stage_label === "string" ? cat.calling_stage_label : "",
      );
      setStageLabelHi(
        typeof cat.calling_stage_label_hi === "string" ? cat.calling_stage_label_hi : "",
      );

      if (typeof cat.festival_slug === "string" && cat.festival_slug) {
        setFestivalSlug(cat.festival_slug);
      }
      if (typeof cat.module_name === "string" && cat.module_name) {
        setModuleName(
          pick(
            locale,
            cat.module_name,
            typeof cat.module_name_hi === "string" ? cat.module_name_hi : "",
          ),
        );
      }
      const modObj = cat.module as Record<string, unknown> | undefined;
      if (modObj) {
        setModuleName(
          pick(
            locale,
            typeof modObj.name === "string" ? modObj.name : "",
            typeof modObj.name_hi === "string" ? modObj.name_hi : "",
          ),
        );
        const festObj = modObj.festival as Record<string, unknown> | undefined;
        if (festObj && typeof festObj.slug === "string") {
          setFestivalSlug(festObj.slug);
        }
      }

      if (mode === "auto") {
        setActiveMode(canManage && !cat.calling_queue_locked ? "setup" : "backstage");
      }
    } else if (!localState.hadLocalCat) {
      setError(replyError(detailRes, t("loadError")));
    }

    if (perfRes.ok && perfRes.data) {
      const serverPerfs = (perfRes.data as unknown as LocalPerformanceRecord[]).map((p) => ({
        ...p,
        category_id: categoryId,
      }));
      // Preserve any locally queued status edits
      const pendingItems = await localDb.sync_outbox
        .where("status")
        .anyOf("QUEUED", "RETRYING")
        .filter((i) => i.entity_type === "PerformanceEntry")
        .toArray();
      const pendingStatusById = new Map<string, string>();
      for (const item of pendingItems) {
        if (typeof item.payload.status === "string") {
          pendingStatusById.set(item.entity_id, item.payload.status);
        }
      }
      const merged = serverPerfs.map((p) =>
        pendingStatusById.has(p.id)
          ? { ...p, status: pendingStatusById.get(p.id)! }
          : p,
      );
      try {
        // People who were taken off the list must not come back when there is no internet.
        const old = await localDb.performances.where("category_id").equals(categoryId).primaryKeys();
        const now = new Set(merged.map((p) => p.id));
        await localDb.performances.bulkDelete(old.filter((id) => !now.has(id)));
        if (merged.length) await localDb.performances.bulkPut(merged);
      } catch {
        // Ignore storage errors
      }
      setPerformances(sortByOrder(merged));
      setHasQueuedMutations(merged.some((p) => pendingStatusById.has(p.id)));
    }

    setLoading(false);
  }, [
    canManage,
    categoryId,
    loadLocal,
    locale,
    maySetUp,
    mode,
    refreshPendingCount,
    replyError,
    t,
  ]);

  useEffect(() => {
    setLoading(true);
    void loadData();
  }, [loadData]);

  const liveSlots = useMemo(() => {
    const performing = performances.find((p) => p.status === "PERFORMING");
    const upNext = performances.find((p) => p.status === "UP_NEXT");
    return {
      nowOnStageSlot: performing ? performing.order_number : null,
      upNextSlot: upNext ? upNext.order_number : null,
    };
  }, [performances]);

  const moveRow = (index: number, direction: -1 | 1) => {
    const targetIdx = index + direction;
    if (targetIdx < 0 || targetIdx >= performances.length) return;
    const next = [...performances];
    const [moved] = next.splice(index, 1);
    next.splice(targetIdx, 0, moved!);
    setPerformances(next.map((p, idx) => ({ ...p, order_number: idx + 1 })));
  };

  const handleSaveQueue = async (nextLocked?: boolean) => {
    if (!maySetUp) return;
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setError(t("offlineSetupNotice"));
      return;
    }

    const durationTrim = slotDuration.trim();
    let parsedDuration: number | null = null;
    if (durationTrim) {
      const n = Number(durationTrim);
      if (!Number.isInteger(n) || n < 1 || n > 180) {
        setError(t("invalidDuration"));
        return;
      }
      parsedDuration = n;
    }

    const targetLock = nextLocked !== undefined ? nextLocked : isLocked;
    const payload: CallingQueueConfig = {
      ordered_entry_ids: performances.map((p) => p.id),
      calling_queue_locked: targetLock,
      calling_session_starts_at: fromDatetimeLocalValue(sessionStartsAt),
      calling_slot_duration_minutes: parsedDuration,
      calling_stage_label: stageLabelEn.trim(),
      calling_stage_label_hi: stageLabelHi.trim(),
    };

    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await orOffline(
      configureCategoryCallingQueue(categoryId, canManage ? payload : { ordered_entry_ids: payload.ordered_entry_ids }),
    );
    setBusy(false);

    if (!res.ok || !res.data) {
      setError(replyError(res, t("saveError")));
      return;
    }

    const d = res.data;
    setIsLocked(Boolean(d.calling_queue_locked));
    setSessionStartsAt(toDatetimeLocalValue(d.calling_session_starts_at));
    setSlotDuration(
      typeof d.calling_slot_duration_minutes === "number"
        ? String(d.calling_slot_duration_minutes)
        : "",
    );
    setStageLabelEn(d.calling_stage_label ?? "");
    setStageLabelHi(d.calling_stage_label_hi ?? "");

    if (Array.isArray(d.performances)) {
      const synced = sortByOrder(
        (d.performances as unknown as LocalPerformanceRecord[]).map((p) => ({
          ...p,
          category_id: categoryId,
        })),
      );
      setPerformances(synced);
      try {
        if (synced.length) await localDb.performances.bulkPut(synced);
      } catch {
        // Ignore storage errors
      }
    }

    try {
      const existingCat = await localDb.categories.get(categoryId);
      if (existingCat) {
        await localDb.categories.put({
          ...existingCat,
          calling_queue_locked: Boolean(d.calling_queue_locked),
          calling_session_starts_at: d.calling_session_starts_at ?? null,
          calling_slot_duration_minutes: d.calling_slot_duration_minutes ?? null,
          calling_stage_label: d.calling_stage_label ?? "",
          calling_stage_label_hi: d.calling_stage_label_hi ?? "",
          now_on_stage_slot: d.now_on_stage_slot ?? null,
          up_next_slot: d.up_next_slot ?? null,
          version: d.category_version ?? existingCat.version,
        });
      }
    } catch {
      // Ignore storage errors
    }

    if (nextLocked === false && waiting > 0) await loadData();
    if (nextLocked === true) setNotice(t("lockedNote"));
    else if (nextLocked === false) setNotice(t("unlockedNote"));
    else setNotice(t(onlyOrder ? "orderSaved" : "savedNote"));
  };

  const handleStageStatus = async (
    entry: LocalPerformanceRecord,
    nextStatus: PerformanceStageStatusValue,
  ) => {
    setError(null);
    setNotice(null);

    const prevList = performances;
    const optimistic = performances.map((p) => {
      if (p.id === entry.id) return { ...p, status: nextStatus };
      if (
        nextStatus === "PERFORMING" &&
        autoCompleteCurrent &&
        p.status === "PERFORMING"
      ) {
        return { ...p, status: "COMPLETED" };
      }
      return p;
    });
    setPerformances(optimistic);

    try {
      await enqueuePerformanceStageStatus({
        entryId: entry.id,
        status: nextStatus,
        autoCompleteCurrent: nextStatus === "PERFORMING" && autoCompleteCurrent,
        summary: `#${entry.order_number} ${entry.performer_name} → ${nextStatus}`,
      });
      setHasQueuedMutations(true);

      if (typeof navigator === "undefined" || !navigator.onLine) {
        setIsOffline(true);
        setNotice(t("offlineStatusQueued"));
        return;
      }

      // The status is already saved on this device; if the site cannot be reached it syncs later.
      const outcome = await runSyncNow().catch(() => null);
      if (!outcome) {
        setIsOffline(true);
        setNotice(t("offlineStatusQueued"));
        await refreshPendingCount();
        return;
      }
      const rejected = outcome.rejected.find(
        (r) => r.entity_type === "PerformanceEntry" && r.entity_id === entry.id,
      );
      if (rejected) {
        setPerformances(prevList);
        setError(replyError(syncRejectionReply(rejected), t("statusUpdateError")));
        return;
      }

      const stillPending = await refreshPendingCount();
      if (stillPending > 0 || !outcome.pulled) {
        setNotice(t("offlineStatusQueued"));
      } else {
        setNotice(t("statusUpdated"));
      }
    } catch {
      setPerformances(prevList);
      setError(t("statusUpdateError"));
    }
  };

  const statusBadge = (status: string) => {
    switch (status) {
      case "PERFORMING":
        return {
          label: t("statusPerforming"),
          className: "bg-emerald-700 text-white",
        };
      case "UP_NEXT":
        return {
          label: t("statusUpNext"),
          className: "bg-amber-500 text-stone-950",
        };
      case "COMPLETED":
        return {
          label: t("statusCompleted"),
          className: "bg-stone-200 text-stone-900 dark:bg-stone-700 dark:text-stone-100",
        };
      case "ABSENT":
        return {
          label: t("statusAbsent"),
          className: "bg-rose-100 text-rose-900 dark:bg-rose-950/60 dark:text-rose-200",
        };
      default:
        return {
          label: t("statusScheduled"),
          className: "bg-secondary text-secondary-foreground",
        };
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-10 w-48 animate-pulse rounded-lg bg-muted" />
        <LoadingBox className="h-44 rounded-2xl bg-muted" />
      </div>
    );
  }

  if (accessDenied) {
    return (
      <div className="space-y-3 rounded-2xl border border-border bg-card p-6 text-center">
        <ShieldAlert className="mx-auto h-8 w-8 text-destructive" />
        <h2 className="font-heading text-xl font-bold">{t("accessDeniedTitle")}</h2>
        <p className="text-base text-muted-foreground">{t("accessDeniedBody")}</p>
        <Link
          href={backHref || "/work"}
          className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold"
        >
          <ArrowLeft className="h-4 w-4" />
          {backLabel || t("backToWorkspace")}
        </Link>
      </div>
    );
  }

  if (notFound) {
    return (
      <div className="space-y-3 rounded-2xl border border-border bg-card p-6 text-center">
        <h2 className="font-heading text-xl font-bold">
          {isOffline ? t("offlineTitle") : t("notFound")}
        </h2>
        {isOffline ? (
          <p className="text-base text-muted-foreground">{t("offlineBody")}</p>
        ) : null}
        <Link
          href={backHref || "/work"}
          className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold"
        >
          <ArrowLeft className="h-4 w-4" />
          {backLabel || t("backToWorkspace")}
        </Link>
      </div>
    );
  }

  const heading = [moduleName, categoryName].filter(Boolean).join(" · ") || t("title");
  const displayStage = pick(locale, stageLabelEn, stageLabelHi);
  const formattedStart = formatSessionStart(
    fromDatetimeLocalValue(sessionStartsAt),
    locale,
  );

  return (
    <div className="mx-auto max-w-4xl space-y-4 overflow-x-hidden pb-10">
      {/* Header */}
      <header className="space-y-3 rounded-2xl border border-border bg-card p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link
            href={
              backHref ||
              (!maySetUp || !festivalSlug
                ? "/work"
                : onlyOrder
                  ? `/work/events/${festivalSlug}/control`
                  : `/work/events/${festivalSlug}?tab=games`)
            }
            className="inline-flex min-h-12 items-center gap-1.5 rounded-lg px-2 text-base font-semibold text-muted-foreground hover:bg-secondary hover:text-foreground"
          >
            <ArrowLeft className="h-4 w-4 shrink-0" />
            <span>{backLabel || t(!maySetUp || !festivalSlug ? "backToWorkspace" : onlyOrder ? "backToControl" : "backToEvent")}</span>
          </Link>

          {festivalSlug && !onlyOrder && (
            <Link
              href={`/work/events/${encodeURIComponent(festivalSlug)}/paperwork?doc_type=stage_queue&category_id=${encodeURIComponent(categoryId)}`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold text-foreground hover:bg-secondary"
            >
              <Printer className="h-4 w-4 shrink-0" />
              <span>{t("printCueSheet")}</span>
            </Link>
          )}
        </div>

        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h1 className="break-words font-heading text-2xl font-extrabold leading-tight">
              {heading}
            </h1>
          </div>
          <span
            className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-3 py-1 text-base font-bold ${
              isLocked
                ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
                : "bg-secondary text-secondary-foreground"
            }`}
          >
            {isLocked ? (
              <Lock className="h-4 w-4 shrink-0" />
            ) : (
              <Unlock className="h-4 w-4 shrink-0" />
            )}
            {isLocked ? t("lockedBadge") : t("unlockedBadge")}
          </span>
        </div>

        {/* Live Stage Banner */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-emerald-300 bg-emerald-50/70 px-3.5 py-2.5 text-base dark:border-emerald-800 dark:bg-emerald-950/40">
          <span className="font-extrabold text-emerald-950 dark:text-emerald-100">
            {liveSlots.nowOnStageSlot
              ? t("nowOnStage", { slot: liveSlots.nowOnStageSlot })
              : t("noOneOnStage")}
          </span>
          {liveSlots.upNextSlot ? (
            <span className="font-semibold text-amber-900 dark:text-amber-200">
              {t("upNextBanner", { slot: liveSlots.upNextSlot })}
            </span>
          ) : null}
          {formattedStart ? (
            <span className="inline-flex items-center gap-1 text-foreground">
              <Clock className="h-4 w-4 shrink-0" />
              {t("sessionStartsDisplay", { time: formattedStart })}
            </span>
          ) : null}
          {displayStage ? (
            <span className="text-foreground">
              {t("stageDisplay", { stage: displayStage })}
            </span>
          ) : null}
        </div>

        {(isOffline || hasQueuedMutations) && (
          <div
            role="status"
            className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:border-amber-700 dark:bg-amber-950/50 dark:text-amber-100"
          >
            <WifiOff className="mt-0.5 h-5 w-5 shrink-0 text-amber-700 dark:text-amber-300" />
            <span>
              {activeMode === "setup"
                ? t("offlineSetupNotice")
                : t("offlineStatusQueued")}
            </span>
          </div>
        )}

        {maySetUp && (
          <div className="grid grid-cols-2 gap-2 pt-1">
            <button
              type="button"
              onClick={() => setActiveMode("setup")}
              className={`min-h-12 rounded-xl border px-3 text-base font-bold transition ${
                activeMode === "setup"
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-background text-foreground hover:bg-secondary"
              }`}
            >
              {t(onlyOrder ? "orderTitle" : "setupTitle")}
            </button>
            <button
              type="button"
              onClick={() => setActiveMode("backstage")}
              className={`min-h-12 rounded-xl border px-3 text-base font-bold transition ${
                activeMode === "backstage"
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-background text-foreground hover:bg-secondary"
              }`}
            >
              {t("backstageTitle")}
            </button>
          </div>
        )}
      </header>

      {error && (
        <p
          role="alert"
          className="rounded-xl bg-destructive/10 px-4 py-3 text-base font-semibold text-destructive"
        >
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="rounded-xl bg-emerald-100 px-4 py-3 text-base font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
        >
          {notice}
        </p>
      )}

      {waiting > 0 && (
        <p role="status" className="rounded-xl bg-amber-100 px-4 py-3 text-base font-semibold text-amber-950 dark:bg-amber-950/50 dark:text-amber-100">
          {t(canManage ? "waiting" : "waitingAsk", { count: waiting })}
        </p>
      )}

      {/* Organizer Setup Mode */}
      {maySetUp && activeMode === "setup" ? (
        <section className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5">
          <div>
            <h2 className="font-heading text-xl font-bold">{t(onlyOrder ? "orderTitle" : "setupTitle")}</h2>
            <p className="text-base text-muted-foreground">{t(onlyOrder ? "orderDesc" : "setupDesc")}</p>
          </div>

          {performances.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border p-5 text-center text-base text-muted-foreground">
              {t("emptyLineup")}
            </p>
          ) : (
            <ul className="space-y-2">
              {performances.map((entry, idx) => (
                <li
                  key={entry.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background p-3"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-baseline gap-2">
                      <span className="rounded-md bg-secondary px-2 py-0.5 text-base font-extrabold tabular-nums">
                        {t("slotLabel", { slot: idx + 1 })}
                      </span>
                      <span className="break-words text-base font-bold text-foreground">
                        {entry.performer_name}
                      </span>
                    </div>
                    {entry.title_or_topic ? (
                      <p className="mt-0.5 break-words text-base text-muted-foreground">
                        {entry.title_or_topic}
                      </p>
                    ) : null}
                  </div>

                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={idx === 0 || isOffline}
                      aria-label={t("moveUp")}
                      onClick={() => moveRow(idx, -1)}
                      className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border bg-card hover:bg-secondary disabled:opacity-40"
                    >
                      <ArrowUp className="h-5 w-5" />
                    </button>
                    <button
                      type="button"
                      disabled={idx === performances.length - 1 || isOffline}
                      aria-label={t("moveDown")}
                      onClick={() => moveRow(idx, 1)}
                      className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border bg-card hover:bg-secondary disabled:opacity-40"
                    >
                      <ArrowDown className="h-5 w-5" />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}

          {canManage && <div className="grid gap-3 border-t border-border pt-4 sm:grid-cols-2">
            <label className="space-y-1">
              <span className="text-base font-semibold">{t("sessionStartsLabel")}</span>
              <input
                type="datetime-local"
                value={sessionStartsAt}
                onChange={(e) => setSessionStartsAt(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base"
              />
              <span className="block text-sm text-muted-foreground">
                {t("sessionStartsHint")}
              </span>
            </label>

            <label className="space-y-1">
              <span className="text-base font-semibold">{t("slotDurationLabel")}</span>
              <input
                type="number"
                min={1}
                max={180}
                value={slotDuration}
                onChange={(e) => setSlotDuration(e.target.value)}
                placeholder="5"
                className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base tabular-nums"
              />
              <span className="block text-sm text-muted-foreground">
                {t("slotDurationHint")}
              </span>
            </label>

            <label className="space-y-1">
              <span className="text-base font-semibold">{t("stageLabelEn")}</span>
              <input
                type="text"
                maxLength={120}
                value={stageLabelEn}
                onChange={(e) => setStageLabelEn(e.target.value)}
                placeholder={t("stageLabelPlaceholderEn")}
                className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base"
              />
            </label>

            <label className="space-y-1">
              <span className="text-base font-semibold">{t("stageLabelHi")}</span>
              <input
                type="text"
                maxLength={120}
                value={stageLabelHi}
                onChange={(e) => setStageLabelHi(e.target.value)}
                placeholder={t("stageLabelPlaceholderHi")}
                className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base"
              />
            </label>
          </div>}

          <div className="flex flex-wrap gap-2 pt-1">
            {canManage && !isLocked && <button
              type="button"
              disabled={busy || isOffline || performances.length === 0}
              onClick={() => void handleSaveQueue(true)}
              className="inline-flex min-h-12 flex-1 items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50 sm:flex-none"
            >
              <Lock className="h-5 w-5 shrink-0" />
              {busy ? t("saving") : t("saveAndLock")}
            </button>}
            <button
              type="button"
              disabled={busy || isOffline}
              onClick={() => void handleSaveQueue()}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold disabled:opacity-50"
            >
              {t(onlyOrder || isLocked ? "orderSave" : "saveOrder")}
            </button>
            {isLocked && canManage && (
              <button
                type="button"
                disabled={busy || isOffline}
                onClick={() => void handleSaveQueue(false)}
                className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border px-4 text-base font-semibold text-muted-foreground hover:text-foreground disabled:opacity-50"
              >
                <Unlock className="h-4 w-4 shrink-0" />
                {t("unlockLabel")}
              </button>
            )}
          </div>
        </section>
      ) : (
        /* Backstage Runner Mode */
        <section className="space-y-3 rounded-2xl border border-border bg-card p-4 sm:p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-heading text-xl font-bold">{t("backstageTitle")}</h2>
              <p className="text-base text-muted-foreground">{t("backstageDesc")}</p>
            </div>
            <label className="flex min-h-12 cursor-pointer items-center gap-2 text-base">
              <input
                type="checkbox"
                checked={autoCompleteCurrent}
                onChange={(e) => setAutoCompleteCurrent(e.target.checked)}
                className="h-5 w-5 rounded border-input"
              />
              <span>{t("autoCompleteLabel")}</span>
            </label>
          </div>

          {performances.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border p-5 text-center text-base text-muted-foreground">
              {t("emptyLineup")}
            </p>
          ) : (
            <ul className="space-y-3">
              {performances.map((entry) => {
                const badge = statusBadge(entry.status);
                const isPerforming = entry.status === "PERFORMING";
                const isUpNext = entry.status === "UP_NEXT";
                const isDone = entry.status === "COMPLETED";
                const isAbsent = entry.status === "ABSENT";

                return (
                  <li
                    key={entry.id}
                    className={`space-y-3 rounded-2xl border p-3.5 ${
                      isPerforming
                        ? "border-emerald-600 bg-emerald-50/70 dark:border-emerald-500 dark:bg-emerald-950/35"
                        : isUpNext
                          ? "border-amber-500 bg-amber-50/60 dark:border-amber-500 dark:bg-amber-950/30"
                          : "border-border bg-background"
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-baseline gap-2">
                          <span className="rounded-md border border-border bg-card px-2 py-0.5 text-base font-black tabular-nums">
                            {t("slotLabel", { slot: entry.order_number })}
                          </span>
                          <span className="break-words text-base font-bold text-foreground">
                            {entry.performer_name}
                          </span>
                        </div>
                        {entry.title_or_topic ? (
                          <p className="mt-0.5 break-words text-base text-muted-foreground">
                            {entry.title_or_topic}
                          </p>
                        ) : null}
                      </div>
                      <span
                        className={`shrink-0 rounded-full px-3 py-1 text-sm font-bold ${badge.className}`}
                      >
                        {badge.label}
                      </span>
                    </div>

                    {/* One-tap backstage controls (>= 48 px) */}
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      <button
                        type="button"
                        onClick={() => void handleStageStatus(entry, "UP_NEXT")}
                        className={`inline-flex min-h-12 items-center justify-center gap-1.5 rounded-lg border px-2 text-base font-bold transition ${
                          isUpNext
                            ? "border-amber-600 bg-amber-500 text-stone-950"
                            : "border-border bg-card text-foreground hover:bg-secondary"
                        }`}
                      >
                        <Clock className="h-4 w-4 shrink-0" />
                        <span>{t("btnUpNext")}</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => void handleStageStatus(entry, "PERFORMING")}
                        className={`inline-flex min-h-12 items-center justify-center gap-1.5 rounded-lg border px-2 text-base font-bold transition ${
                          isPerforming
                            ? "border-emerald-800 bg-emerald-700 text-white"
                            : "border-border bg-card text-foreground hover:bg-secondary"
                        }`}
                      >
                        <Play className="h-4 w-4 shrink-0" />
                        <span>{t("btnOnStage")}</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => void handleStageStatus(entry, "COMPLETED")}
                        className={`inline-flex min-h-12 items-center justify-center gap-1.5 rounded-lg border px-2 text-base font-bold transition ${
                          isDone
                            ? "border-stone-700 bg-stone-700 text-white"
                            : "border-border bg-card text-foreground hover:bg-secondary"
                        }`}
                      >
                        <CheckCircle2 className="h-4 w-4 shrink-0" />
                        <span>{t("btnDone")}</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => void handleStageStatus(entry, "ABSENT")}
                        className={`inline-flex min-h-12 items-center justify-center gap-1.5 rounded-lg border px-2 text-base font-bold transition ${
                          isAbsent
                            ? "border-rose-700 bg-rose-700 text-white"
                            : "border-border bg-card text-foreground hover:bg-secondary"
                        }`}
                      >
                        <UserX className="h-4 w-4 shrink-0" />
                        <span>{t("btnAbsent")}</span>
                      </button>
                    </div>

                    {entry.status !== "SCHEDULED" && (
                      <div className="flex justify-end">
                        <button
                          type="button"
                          onClick={() => void handleStageStatus(entry, "SCHEDULED")}
                          className="inline-flex min-h-12 items-center gap-1.5 rounded-lg px-3 text-base text-muted-foreground hover:bg-secondary hover:text-foreground"
                        >
                          <RotateCcw className="h-4 w-4" />
                          <span>{t("btnReset")}</span>
                        </button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
