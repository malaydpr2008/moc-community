"use client";

import type { DirectPodiumHeat } from "@moc-community/api-client";
import {
  ArrowLeft,
  ArrowRight,
  Award,
  Check,
  Layers,
  Plus,
  Printer,
  ShieldAlert,
  Trash2,
  WifiOff,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  QuickPodiumPanel,
  type PodiumParticipantOption,
} from "@/components/domain/events/quick-podium-panel";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import {
  advanceCategoryPodiumHeats,
  createOrGenerateCategoryPodiumHeats,
  deleteDirectPodiumHeat,
  fetchCategoryDetail,
  listCategoryPodiumHeats,
} from "@/lib/events/api";
import { syncRejectionReply } from "@/lib/events/reply-code";
import {
  localDb,
  type LocalDirectPodiumHeatRecord,
} from "@/lib/offline/db";
import {
  enqueueDirectPodiumHeatCreate,
  enqueueDirectPodiumHeatUpdate,
  hydratePodiumCacheSafely,
  runSyncNow,
} from "@/lib/offline/sync-client";
import { pick } from "@/lib/pick";

export interface DirectPodiumScorerProps {
  categoryId: string;
  initialTab?: "heats" | "podium";
  backHref?: string;
  backLabel?: string;
}

type HeatStatus = "PENDING" | "IN_PROGRESS" | "COMPLETED";

function normalizeHeatRecord(raw: DirectPodiumHeat | LocalDirectPodiumHeatRecord): LocalDirectPodiumHeatRecord {
  return {
    id: raw.id,
    category_id: "category_id" in raw && raw.category_id ? raw.category_id : "",
    round_number: raw.round_number,
    heat_number: raw.heat_number,
    label: raw.label ?? "",
    is_final: Boolean(raw.is_final),
    status: (raw.status as HeatStatus) || "PENDING",
    participant_registration_ids: [...(raw.participant_registration_ids ?? [])],
    qualifier_registration_ids: [...(raw.qualifier_registration_ids ?? [])],
    notes: raw.notes ?? "",
    version: raw.version ?? 1,
    updated_at: raw.updated_at,
  };
}

function splitBalanced<T>(items: T[], heatSize?: number, heatCount?: number): T[][] {
  if (items.length === 0) return [];
  const totalHeats =
    heatCount && heatCount > 0
      ? Math.min(items.length, Math.max(1, Math.floor(heatCount)))
      : Math.max(1, Math.ceil(items.length / Math.max(1, Math.floor(heatSize || 8))));
  const groups: T[][] = Array.from({ length: totalHeats }, () => []);
  items.forEach((item, idx) => {
    groups[idx % totalHeats]!.push(item);
  });
  return groups.filter((g) => g.length > 0);
}

/**
 * Spec 030 US2: Mobile-first, offline-first scorer workspace for `DIRECT_PODIUM`
 * categories (`/work/podium/[categoryId]`). Supports optional balanced heats,
 * qualifier ticks, advancing to Final/next round, and direct 1st/2nd/3rd podium
 * recording with tied ranks and result remarks.
 */
export function DirectPodiumScorer({
  categoryId,
  initialTab,
  backHref,
  backLabel,
}: DirectPodiumScorerProps) {
  const t = useTranslations("directPodium");
  const replyError = useReplyError();
  const locale = useLocale();

  const [activeTab, setActiveTab] = useState<"heats" | "podium">(initialTab ?? "podium");
  const [tabInitialized, setTabInitialized] = useState(Boolean(initialTab));
  const [loading, setLoading] = useState(true);
  const [accessDenied, setAccessDenied] = useState(false);
  const [notFound, setNotFound] = useState(false);
  const [isOffline, setIsOffline] = useState(
    typeof navigator !== "undefined" ? !navigator.onLine : false,
  );
  const [hasQueuedMutations, setHasQueuedMutations] = useState(false);

  const [festivalSlug, setFestivalSlug] = useState<string>("");
  const [categoryName, setCategoryName] = useState<string>("");
  const [categoryVersion, setCategoryVersion] = useState<number>(1);
  const [moduleName, setModuleName] = useState<string>("");
  const [participants, setParticipants] = useState<PodiumParticipantOption[]>([]);
  const [heats, setHeats] = useState<LocalDirectPodiumHeatRecord[]>([]);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Auto-generate heats form state
  const [genRound, setGenRound] = useState(1);
  const [genHeatSize, setGenHeatSize] = useState("8");
  const [genHeatCount, setGenHeatCount] = useState("");
  const [genOnlyCheckedIn, setGenOnlyCheckedIn] = useState(false);
  const [genReplaceRound, setGenReplaceRound] = useState(true);

  // Manual heat form state
  const [showAddHeat, setShowAddHeat] = useState(false);
  const [newHeatRound, setNewHeatRound] = useState(1);
  const [newHeatLabel, setNewHeatLabel] = useState("");
  const [newHeatIsFinal, setNewHeatIsFinal] = useState(false);

  // Advance form state
  const [advanceAsFinal, setAdvanceAsFinal] = useState(true);
  const [advanceHeatSize, setAdvanceHeatSize] = useState("8");
  const [advanceLabel, setAdvanceLabel] = useState("");

  // Confirm delete modal
  const [confirmDeleteHeat, setConfirmDeleteHeat] = useState<LocalDirectPodiumHeatRecord | null>(
    null,
  );

  useEffect(() => {
    const updateOnline = () => setIsOffline(!navigator.onLine);
    window.addEventListener("online", updateOnline);
    window.addEventListener("offline", updateOnline);
    return () => {
      window.removeEventListener("online", updateOnline);
      window.removeEventListener("offline", updateOnline);
    };
  }, []);

  const refreshPendingCount = useCallback(async () => {
    try {
      const heatIds = new Set(heats.map((h) => h.id));
      const count = await localDb.sync_outbox
        .where("status")
        .anyOf("QUEUED", "RETRYING")
        .filter(
          (i) =>
            (i.entity_type === "CategoryPodium" && i.entity_id === categoryId) ||
            (i.entity_type === "DirectPodiumHeat" &&
              (heatIds.has(i.entity_id) || i.payload.category_id === categoryId)),
        )
        .count();
      setHasQueuedMutations(count > 0);
      return count;
    } catch {
      return 0;
    }
  }, [categoryId, heats]);

  const loadLocal = useCallback(async () => {
    try {
      const [localCat, localRegs, localHeats] = await Promise.all([
        localDb.categories.get(categoryId),
        localDb.registrations.where("category_id").equals(categoryId).toArray(),
        localDb.podium_heats.where("category_id").equals(categoryId).toArray(),
      ]);

      if (localCat) {
        setCategoryName(pick(locale, localCat.name, localCat.name_hi));
        if (localCat.version) setCategoryVersion(localCat.version);
        const mod = await localDb.modules.get(localCat.module_id);
        if (mod) {
          setModuleName(pick(locale, mod.name, mod.name_hi));
          const fest = await localDb.festivals.get(mod.festival_id);
          if (fest?.slug) setFestivalSlug(fest.slug);
        }
      }

      const activeLocalRegs = localRegs
        .filter((r) => r.status === "REGISTERED" || r.status === "CHECKED_IN")
        .map((r, idx): PodiumParticipantOption => {
          const rec = r as unknown as Record<string, unknown>;
          return {
            id: r.id,
            display_name: r.display_name,
            display_name_hi:
              typeof rec.display_name_hi === "string" ? rec.display_name_hi : undefined,
            village_unit: r.village_unit,
            village_unit_hi:
              typeof rec.village_unit_hi === "string" ? rec.village_unit_hi : undefined,
            status: r.status,
            serial_no: idx + 1,
          };
        });
      if (activeLocalRegs.length > 0) setParticipants(activeLocalRegs);

      const sortedHeats = [...localHeats].sort((a, b) =>
        a.round_number !== b.round_number
          ? a.round_number - b.round_number
          : a.heat_number - b.heat_number,
      );
      if (sortedHeats.length > 0) {
        setHeats(sortedHeats);
        if (!tabInitialized) {
          setActiveTab("heats");
          setTabInitialized(true);
        }
      }
      return { hadLocalCat: Boolean(localCat), hadLocalHeats: sortedHeats.length > 0 };
    } catch {
      return { hadLocalCat: false, hadLocalHeats: false };
    }
  }, [categoryId, locale, tabInitialized]);

  const loadData = useCallback(async () => {
    setError(null);
    const localState = await loadLocal();
    const onlineNow = typeof navigator === "undefined" ? true : navigator.onLine;
    setIsOffline(!onlineNow);

    if (!onlineNow) {
      setNotFound(!localState.hadLocalCat);
      setLoading(false);
      await refreshPendingCount();
      return;
    }

    const [detailRes, heatsRes] = await Promise.all([
      orOffline(fetchCategoryDetail(categoryId)),
      orOffline(listCategoryPodiumHeats(categoryId)),
    ]);
    if (detailRes.status === 0 || heatsRes.status === 0) {
      // The phone has signal but the site cannot be reached (for example a power cut at the
      // server): keep working from the copy saved on this device.
      setIsOffline(true);
      setNotFound(!localState.hadLocalCat);
      setLoading(false);
      await refreshPendingCount();
      return;
    }

    if (detailRes.status === 404) {
      setNotFound(true);
      setLoading(false);
      return;
    }
    if (heatsRes.status === 403 || heatsRes.status === 401) {
      setAccessDenied(true);
      setLoading(false);
      return;
    }

    if (detailRes.ok && detailRes.data) {
      const cat = detailRes.data as unknown as Record<string, unknown>;
      setCategoryName(
        pick(
          locale,
          typeof cat.name === "string" ? cat.name : "",
          typeof cat.name_hi === "string" ? cat.name_hi : "",
        ),
      );
      if (typeof cat.version === "number" && cat.version > 0) {
        setCategoryVersion(cat.version);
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

      const regs = (detailRes.data.registrations ?? []) as Array<Record<string, unknown>>;
      const active = regs
        .filter((r) => r.status === "REGISTERED" || r.status === "CHECKED_IN")
        .map((r, idx): PodiumParticipantOption => ({
          id: String(r.id),
          display_name: String(r.display_name ?? ""),
          display_name_hi:
            typeof r.display_name_hi === "string" ? r.display_name_hi : undefined,
          village_unit: typeof r.village_unit === "string" ? r.village_unit : "",
          village_unit_hi:
            typeof r.village_unit_hi === "string" ? r.village_unit_hi : undefined,
          status: String(r.status ?? ""),
          serial_no: idx + 1,
        }));
      setParticipants(active);
    } else if (!localState.hadLocalCat) {
      setError(replyError(detailRes, t("loadError")));
    }

    if (heatsRes.ok && heatsRes.data) {
      const serverHeats = (heatsRes.data.heats ?? []).map((h) => ({
        ...normalizeHeatRecord(h),
        category_id: categoryId,
      }));
      await hydratePodiumCacheSafely({
        podiumHeats: serverHeats as unknown as Array<Record<string, unknown>>,
      });
      const mergedLocal = await localDb.podium_heats
        .where("category_id")
        .equals(categoryId)
        .toArray();
      const sorted = [...mergedLocal].sort((a, b) =>
        a.round_number !== b.round_number
          ? a.round_number - b.round_number
          : a.heat_number - b.heat_number,
      );
      setHeats(sorted);
      if (!tabInitialized) {
        setActiveTab(sorted.length > 0 ? "heats" : "podium");
        setTabInitialized(true);
      }
    }

    await refreshPendingCount();
    setLoading(false);
  }, [categoryId, loadLocal, locale, refreshPendingCount, replyError, t, tabInitialized]);

  useEffect(() => {
    setLoading(true);
    void loadData();
  }, [loadData]);

  const participantMap = useMemo(() => {
    const map = new Map<string, PodiumParticipantOption>();
    for (const p of participants) map.set(p.id, p);
    return map;
  }, [participants]);

  const rounds = useMemo(() => {
    const grouped = new Map<number, LocalDirectPodiumHeatRecord[]>();
    for (const h of heats) {
      const list = grouped.get(h.round_number) ?? [];
      list.push(h);
      grouped.set(h.round_number, list);
    }
    return [...grouped.entries()]
      .sort((a, b) => a[0] - b[0])
      .map(([roundNumber, roundHeats]) => ({
        roundNumber,
        heats: [...roundHeats].sort((a, b) => a.heat_number - b.heat_number),
      }));
  }, [heats]);

  const syncAfterOfflineEnqueue = async (fallbackMessage: string) => {
    setHasQueuedMutations(true);
    if (typeof navigator === "undefined" || !navigator.onLine) {
      setIsOffline(true);
      setNotice(fallbackMessage);
      return;
    }
    // The change is already saved on this device; if the site cannot be reached it syncs later.
    const outcome = await runSyncNow().catch(() => null);
    if (!outcome) {
      setIsOffline(true);
      setNotice(fallbackMessage);
      await refreshPendingCount();
      return;
    }
    const rejected = outcome.rejected.find((r) => r.entity_type === "DirectPodiumHeat");
    if (rejected) {
      setError(replyError(syncRejectionReply(rejected), t("loadError")));
    } else if (!outcome.pulled) {
      setNotice(fallbackMessage);
    }
    await refreshPendingCount();
  };

  const persistHeatPatch = async (
    heat: LocalDirectPodiumHeatRecord,
    patch: Partial<
      Pick<
        LocalDirectPodiumHeatRecord,
        | "label"
        | "is_final"
        | "status"
        | "participant_registration_ids"
        | "qualifier_registration_ids"
        | "notes"
      >
    >,
  ) => {
    setError(null);
    setNotice(null);
    const updated: LocalDirectPodiumHeatRecord = {
      ...heat,
      ...patch,
      updated_at: new Date().toISOString(),
    };
    setHeats((prev) => prev.map((h) => (h.id === heat.id ? updated : h)));
    await enqueueDirectPodiumHeatUpdate({
      heatId: heat.id,
      baseVersion: heat.version ?? 1,
      payload: patch as Record<string, unknown>,
      localRecord: updated,
      summary: `Heat ${heat.round_number}.${heat.heat_number}`,
    });
    await syncAfterOfflineEnqueue(t("offlineQueuedNote"));
  };

  const handleToggleQualifier = async (
    heat: LocalDirectPodiumHeatRecord,
    registrationId: string,
  ) => {
    const current = new Set(heat.qualifier_registration_ids ?? []);
    if (current.has(registrationId)) {
      current.delete(registrationId);
    } else {
      current.add(registrationId);
    }
    await persistHeatPatch(heat, {
      qualifier_registration_ids: [...current],
    });
  };

  const handleMoveParticipant = async (
    fromHeat: LocalDirectPodiumHeatRecord,
    toHeatId: string,
    registrationId: string,
  ) => {
    if (!toHeatId || toHeatId === fromHeat.id) return;
    const toHeat = heats.find((h) => h.id === toHeatId);
    if (!toHeat) return;

    const nextFromParticipants = fromHeat.participant_registration_ids.filter(
      (id) => id !== registrationId,
    );
    const nextFromQualifiers = fromHeat.qualifier_registration_ids.filter(
      (id) => id !== registrationId,
    );
    const nextToParticipants = toHeat.participant_registration_ids.includes(registrationId)
      ? toHeat.participant_registration_ids
      : [...toHeat.participant_registration_ids, registrationId];

    await persistHeatPatch(fromHeat, {
      participant_registration_ids: nextFromParticipants,
      qualifier_registration_ids: nextFromQualifiers,
    });
    await persistHeatPatch(toHeat, {
      participant_registration_ids: nextToParticipants,
    });
  };

  const handleGenerateHeats = async () => {
    setError(null);
    setNotice(null);
    const onlineNow = typeof navigator === "undefined" ? true : navigator.onLine;
    setIsOffline(!onlineNow);

    const heatCountVal = genHeatCount.trim() ? Number(genHeatCount) : null;
    const heatSizeVal = genHeatSize.trim() ? Number(genHeatSize) : null;

    if (!onlineNow && genReplaceRound) {
      setError(t("replaceOnlineOnly"));
      return;
    }

    setBusy(true);
    try {
      if (onlineNow) {
        const res = await orOffline(
          createOrGenerateCategoryPodiumHeats(categoryId, {
            action: "generate",
            round_number: genRound,
            heat_size: heatCountVal ? null : heatSizeVal || 8,
            heat_count: heatCountVal || null,
            only_checked_in: genOnlyCheckedIn,
            replace_existing_round: genReplaceRound,
          }),
        );
        if (res.status === 0) {
          // The phone has signal but the site cannot be reached: add the heats on this device
          // instead, as when offline. Replacing a round needs the site.
          setIsOffline(true);
          if (genReplaceRound) {
            setError(t("replaceOnlineOnly"));
            return;
          }
        } else {
          if (!res.ok || !res.data) {
            setError(replyError(res, t("loadError")));
            return;
          }
          const serverHeats = (res.data.heats ?? []).map((h) => ({
            ...normalizeHeatRecord(h),
            category_id: categoryId,
          }));
          if (genReplaceRound) {
            const oldRoundKeys = (
              await localDb.podium_heats
                .where("category_id")
                .equals(categoryId)
                .filter((h) => h.round_number === genRound)
                .primaryKeys()
            );
            if (oldRoundKeys.length) await localDb.podium_heats.bulkDelete(oldRoundKeys);
          }
          await hydratePodiumCacheSafely({
            podiumHeats: serverHeats as unknown as Array<Record<string, unknown>>,
          });
          const fresh = await localDb.podium_heats
            .where("category_id")
            .equals(categoryId)
            .toArray();
          setHeats(
            [...fresh].sort((a, b) =>
              a.round_number !== b.round_number
                ? a.round_number - b.round_number
                : a.heat_number - b.heat_number,
            ),
          );
          return;
        }
      }

      // Offline non-destructive generation: append new heats to round
      const eligible = participants.filter((p) =>
        genOnlyCheckedIn ? p.status === "CHECKED_IN" : true,
      );
      const groups = splitBalanced(
        eligible,
        heatCountVal ? undefined : heatSizeVal || 8,
        heatCountVal || undefined,
      );
      const existingMax = heats
        .filter((h) => h.round_number === genRound)
        .reduce((max, h) => Math.max(max, h.heat_number), 0);
      const created: LocalDirectPodiumHeatRecord[] = [];
      for (let i = 0; i < groups.length; i += 1) {
        const heatNum = existingMax + i + 1;
        const { record } = await enqueueDirectPodiumHeatCreate({
          categoryId,
          roundNumber: genRound,
          heatNumber: heatNum,
          label: `Heat ${heatNum}`,
          isFinal: false,
          status: "PENDING",
          participantRegistrationIds: groups[i]!.map((p) => p.id),
          qualifierRegistrationIds: [],
          summary: `Heat ${genRound}.${heatNum}`,
        });
        created.push(record);
      }
      setHeats((prev) =>
        [...prev, ...created].sort((a, b) =>
          a.round_number !== b.round_number
            ? a.round_number - b.round_number
            : a.heat_number - b.heat_number,
        ),
      );
      setHasQueuedMutations(true);
      setNotice(t("offlineQueuedNote"));
    } finally {
      setBusy(false);
    }
  };

  const handleAddManualHeat = async () => {
    setError(null);
    setNotice(null);
    const existingMax = heats
      .filter((h) => h.round_number === newHeatRound)
      .reduce((max, h) => Math.max(max, h.heat_number), 0);
    const heatNum = existingMax + 1;
    const label = newHeatLabel.trim() || (newHeatIsFinal ? "Final" : `Heat ${heatNum}`);
    setBusy(true);
    try {
      const { record } = await enqueueDirectPodiumHeatCreate({
        categoryId,
        roundNumber: newHeatRound,
        heatNumber: heatNum,
        label,
        isFinal: newHeatIsFinal,
        status: "PENDING",
        participantRegistrationIds: [],
        qualifierRegistrationIds: [],
        summary: `Create ${label}`,
      });
      setHeats((prev) =>
        [...prev, record].sort((a, b) =>
          a.round_number !== b.round_number
            ? a.round_number - b.round_number
            : a.heat_number - b.heat_number,
        ),
      );
      setNewHeatLabel("");
      setNewHeatIsFinal(false);
      setShowAddHeat(false);
      await syncAfterOfflineEnqueue(t("offlineQueuedNote"));
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteHeatConfirmed = async () => {
    const target = confirmDeleteHeat;
    setConfirmDeleteHeat(null);
    if (!target) return;
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setError(t("deleteOnlineOnly"));
      return;
    }
    setBusy(true);
    setError(null);
    const res = await orOffline(deleteDirectPodiumHeat(target.id));
    setBusy(false);
    if (!res.ok) {
      setError(replyError(res, t("loadError")));
      return;
    }
    setHeats((prev) => prev.filter((h) => h.id !== target.id));
    try {
      await localDb.podium_heats.delete(target.id);
    } catch {
      // Ignore cache delete errors
    }
  };

  const handleAdvanceRound = async (fromRoundNumber: number) => {
    setError(null);
    setNotice(null);
    const roundHeats = heats.filter((h) => h.round_number === fromRoundNumber);
    const seen = new Set<string>();
    const qualifiers: string[] = [];
    for (const h of roundHeats) {
      for (const id of h.qualifier_registration_ids ?? []) {
        if (!seen.has(id)) {
          seen.add(id);
          qualifiers.push(id);
        }
      }
    }
    if (qualifiers.length === 0) {
      setError(t("noQualifiersError"));
      return;
    }

    const onlineNow = typeof navigator === "undefined" ? true : navigator.onLine;
    setIsOffline(!onlineNow);
    setBusy(true);
    try {
      if (onlineNow) {
        const res = await orOffline(
          advanceCategoryPodiumHeats(categoryId, {
            from_round_number: fromRoundNumber,
            as_final: advanceAsFinal,
            heat_size: advanceAsFinal ? null : Number(advanceHeatSize) || 8,
            label: advanceLabel.trim() || (advanceAsFinal ? "Final" : ""),
          }),
        );
        if (res.status === 0) {
          // The phone has signal but the site cannot be reached: make the next round on this
          // device instead, as when offline.
          setIsOffline(true);
        } else {
          if (!res.ok || !res.data) {
            setError(replyError(res, t("loadError")));
            return;
          }
          const returned = (res.data.heats ?? []).map((h) => ({
            ...normalizeHeatRecord(h),
            category_id: categoryId,
          }));
          await hydratePodiumCacheSafely({
            podiumHeats: returned as unknown as Array<Record<string, unknown>>,
          });
          const fresh = await localDb.podium_heats
            .where("category_id")
            .equals(categoryId)
            .toArray();
          setHeats(
            [...fresh].sort((a, b) =>
              a.round_number !== b.round_number
                ? a.round_number - b.round_number
                : a.heat_number - b.heat_number,
            ),
          );
          setAdvanceLabel("");
          return;
        }
      }

      // Offline advancement: create next round heat(s) + mark prior round COMPLETED
      const nextRound = fromRoundNumber + 1;
      const existingNextMax = heats
        .filter((h) => h.round_number === nextRound)
        .reduce((max, h) => Math.max(max, h.heat_number), 0);
      const groups = advanceAsFinal
        ? [qualifiers]
        : splitBalanced(qualifiers, Number(advanceHeatSize) || 8);
      const created: LocalDirectPodiumHeatRecord[] = [];
      for (let i = 0; i < groups.length; i += 1) {
        const heatNum = existingNextMax + i + 1;
        const lbl = advanceLabel.trim()
          ? groups.length === 1
            ? advanceLabel.trim()
            : `${advanceLabel.trim()} ${heatNum}`
          : advanceAsFinal
            ? "Final"
            : `Heat ${heatNum}`;
        const { record } = await enqueueDirectPodiumHeatCreate({
          categoryId,
          roundNumber: nextRound,
          heatNumber: heatNum,
          label: lbl,
          isFinal: advanceAsFinal,
          status: "PENDING",
          participantRegistrationIds: groups[i]!,
          qualifierRegistrationIds: [],
          summary: `Advance ${lbl}`,
        });
        created.push(record);
      }

      for (const h of roundHeats) {
        if (h.status !== "COMPLETED") {
          await enqueueDirectPodiumHeatUpdate({
            heatId: h.id,
            baseVersion: h.version ?? 1,
            payload: { status: "COMPLETED" },
            localRecord: { ...h, status: "COMPLETED" },
            summary: `Complete ${h.label || `Heat ${h.heat_number}`}`,
          });
        }
      }

      setHeats((prev) =>
        [
          ...prev.map((h) =>
            h.round_number === fromRoundNumber ? { ...h, status: "COMPLETED" as const } : h,
          ),
          ...created,
        ].sort((a, b) =>
          a.round_number !== b.round_number
            ? a.round_number - b.round_number
            : a.heat_number - b.heat_number,
        ),
      );
      setAdvanceLabel("");
      setHasQueuedMutations(true);
      setNotice(t("offlineQueuedNote"));
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-10 w-48 animate-pulse rounded-lg bg-muted" />
        <div className="h-44 animate-pulse rounded-2xl bg-muted" />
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

  const listHeading = [moduleName, categoryName].filter(Boolean).join(" · ") || t("title");

  return (
    <div className="mx-auto max-w-4xl space-y-4 overflow-x-hidden pb-10">
      {/* Header */}
      <header className="space-y-3 rounded-2xl border border-border bg-card p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link
            href={backHref || "/work"}
            className="inline-flex min-h-12 items-center gap-1.5 rounded-lg px-2 text-base font-semibold text-muted-foreground hover:bg-secondary hover:text-foreground"
          >
            <ArrowLeft className="h-4 w-4 shrink-0" />
            <span>{backLabel || t("backToWorkspace")}</span>
          </Link>

          {festivalSlug && (
            <Link
              href={`/work/events/${encodeURIComponent(festivalSlug)}/paperwork?doc_type=heats&category_id=${encodeURIComponent(categoryId)}`}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold text-foreground hover:bg-secondary"
            >
              <Printer className="h-4 w-4 shrink-0" />
              <span>{t("printHeatSheet")}</span>
            </Link>
          )}
        </div>

        <div className="min-w-0">
          <h1 className="break-words font-heading text-2xl font-extrabold leading-tight">
            {listHeading}
          </h1>
          <p className="mt-1 text-base text-muted-foreground">{t("subtitle")}</p>
        </div>

        {(isOffline || hasQueuedMutations) && (
          <div
            role="status"
            className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3 text-base text-amber-950 dark:border-amber-700 dark:bg-amber-950/50 dark:text-amber-100"
          >
            <WifiOff className="mt-0.5 h-5 w-5 shrink-0 text-amber-700 dark:text-amber-300" />
            <span>{isOffline ? t("offlineDestructiveNotice") : t("offlineQueuedNote")}</span>
          </div>
        )}

        {/* Primary Tabs (>= 48 px) */}
        <div className="grid grid-cols-2 gap-2 pt-1">
          <button
            type="button"
            onClick={() => setActiveTab("heats")}
            className={`inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border text-base font-bold transition ${
              activeTab === "heats"
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-background text-foreground hover:bg-secondary"
            }`}
          >
            <Layers className="h-5 w-5 shrink-0" />
            {t("tabHeats")} ({heats.length})
          </button>
          <button
            type="button"
            onClick={() => setActiveTab("podium")}
            className={`inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border text-base font-bold transition ${
              activeTab === "podium"
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-background text-foreground hover:bg-secondary"
            }`}
          >
            <Award className="h-5 w-5 shrink-0" />
            {t("tabPodium")}
          </button>
        </div>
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

      {activeTab === "podium" ? (
        <QuickPodiumPanel
          categoryId={categoryId}
          listName={listHeading}
          initialEntries={participants}
          initialBaseVersion={categoryVersion}
          onChanged={async () => {
            await refreshPendingCount();
          }}
        />
      ) : (
        <div className="space-y-4">
          {/* Auto-generate balanced heats */}
          <section className="space-y-3 rounded-2xl border border-border bg-card p-4 sm:p-5">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <h2 className="font-heading text-lg font-bold">{t("generateTitle")}</h2>
                <p className="text-base text-muted-foreground">{t("generateHint")}</p>
              </div>
              <button
                type="button"
                onClick={() => setShowAddHeat((v) => !v)}
                className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:bg-secondary"
              >
                <Plus className="h-4 w-4 shrink-0" />
                {t("addHeatButton")}
              </button>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <label className="space-y-1">
                <span className="text-base font-semibold">{t("roundLabel")}</span>
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={genRound}
                  onChange={(e) => setGenRound(Math.max(1, Number(e.target.value) || 1))}
                  className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base tabular-nums"
                />
              </label>
              <label className="space-y-1">
                <span className="text-base font-semibold">{t("heatSizeLabel")}</span>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={genHeatSize}
                  onChange={(e) => setGenHeatSize(e.target.value)}
                  disabled={Boolean(genHeatCount.trim())}
                  className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base tabular-nums disabled:opacity-50"
                />
              </label>
              <label className="space-y-1">
                <span className="text-base font-semibold">{t("heatCountLabel")}</span>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={genHeatCount}
                  onChange={(e) => setGenHeatCount(e.target.value)}
                  placeholder="—"
                  className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base tabular-nums"
                />
              </label>
            </div>

            <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:gap-5">
              <label className="flex min-h-12 cursor-pointer items-center gap-2.5 text-base">
                <input
                  type="checkbox"
                  checked={genOnlyCheckedIn}
                  onChange={(e) => setGenOnlyCheckedIn(e.target.checked)}
                  className="h-5 w-5 rounded border-input"
                />
                <span>{t("onlyCheckedInLabel")}</span>
              </label>
              <label
                className={`flex min-h-12 items-center gap-2.5 text-base ${
                  isOffline ? "cursor-not-allowed opacity-60" : "cursor-pointer"
                }`}
              >
                <input
                  type="checkbox"
                  disabled={isOffline}
                  checked={!isOffline && genReplaceRound}
                  onChange={(e) => setGenReplaceRound(e.target.checked)}
                  className="h-5 w-5 rounded border-input"
                />
                <span>{t("replaceRoundLabel")}</span>
              </label>
            </div>
            {isOffline && (
              <p className="text-base text-amber-800 dark:text-amber-300">
                {t("replaceOnlineOnly")}
              </p>
            )}

            <button
              type="button"
              disabled={busy || participants.length === 0}
              onClick={() => void handleGenerateHeats()}
              className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50 sm:w-auto"
            >
              <Layers className="h-5 w-5 shrink-0" />
              {busy ? t("generating") : t("generateButton")}
            </button>
          </section>

          {/* Add manual heat panel */}
          {showAddHeat && (
            <section className="space-y-3 rounded-2xl border border-dashed border-primary/60 bg-card p-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="space-y-1">
                  <span className="text-base font-semibold">{t("roundLabel")}</span>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={newHeatRound}
                    onChange={(e) => setNewHeatRound(Math.max(1, Number(e.target.value) || 1))}
                    className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base tabular-nums"
                  />
                </label>
                <label className="space-y-1">
                  <span className="text-base font-semibold">{t("heatNumberLabel")}</span>
                  <input
                    type="text"
                    maxLength={80}
                    value={newHeatLabel}
                    onChange={(e) => setNewHeatLabel(e.target.value)}
                    placeholder={t("heatLabelPlaceholder")}
                    className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base"
                  />
                </label>
              </div>
              <label className="flex min-h-12 cursor-pointer items-center gap-2.5 text-base">
                <input
                  type="checkbox"
                  checked={newHeatIsFinal}
                  onChange={(e) => setNewHeatIsFinal(e.target.checked)}
                  className="h-5 w-5 rounded border-input"
                />
                <span>{t("isFinalLabel")}</span>
              </label>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleAddManualHeat()}
                  className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50"
                >
                  <Check className="h-5 w-5" />
                  {t("saveHeat")}
                </button>
                <button
                  type="button"
                  onClick={() => setShowAddHeat(false)}
                  className="inline-flex min-h-12 items-center rounded-lg border border-border px-4 text-base font-semibold"
                >
                  {t("cancel")}
                </button>
              </div>
            </section>
          )}

          {/* Heats grouped by round */}
          {rounds.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-border bg-card p-6 text-center text-base text-muted-foreground">
              {t("noHeatsYet")}
            </p>
          ) : (
            rounds.map((round) => {
              const otherHeatsById = round.heats;
              const roundQualifiersCount = new Set(
                round.heats.flatMap((h) => h.qualifier_registration_ids ?? []),
              ).size;

              return (
                <section key={`round-${round.roundNumber}`} className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 px-1">
                    <h2 className="font-heading text-xl font-bold">
                      {t("roundLabel")} {round.roundNumber}
                    </h2>
                    <span className="text-base text-muted-foreground">
                      {t("qualifiersCount", { count: roundQualifiersCount })}
                    </span>
                  </div>

                  {round.heats.map((heat) => {
                    const displayLabel =
                      (heat.label ?? "").trim() ||
                      `${t("heatNumberLabel")} ${heat.heat_number}`;
                    const otherHeats = otherHeatsById.filter((h) => h.id !== heat.id);

                    return (
                      <article
                        key={heat.id}
                        className="space-y-3 rounded-2xl border border-border bg-card p-4"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-2">
                              <h3 className="break-words font-heading text-lg font-bold">
                                {displayLabel}
                              </h3>
                              {heat.is_final && (
                                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-bold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                  {t("finalBadge")}
                                </span>
                              )}
                            </div>
                            <p className="text-base text-muted-foreground">
                              {t("participantsCount", {
                                count: heat.participant_registration_ids.length,
                              })}{" "}
                              ·{" "}
                              {t("qualifiersCount", {
                                count: heat.qualifier_registration_ids.length,
                              })}
                            </p>
                          </div>

                          <div className="flex flex-wrap items-center gap-2">
                            <select
                              aria-label={t("statusLabel")}
                              value={heat.status}
                              onChange={(e) =>
                                void persistHeatPatch(heat, {
                                  status: e.target.value as HeatStatus,
                                })
                              }
                              className="min-h-12 rounded-lg border border-input bg-background px-3 text-base font-semibold"
                            >
                              <option value="PENDING">{t("statusPending")}</option>
                              <option value="IN_PROGRESS">{t("statusInProgress")}</option>
                              <option value="COMPLETED">{t("statusCompleted")}</option>
                            </select>

                            <button
                              type="button"
                              disabled={isOffline || busy}
                              title={isOffline ? t("deleteOnlineOnly") : t("deleteHeat")}
                              aria-label={t("deleteHeat")}
                              onClick={() => setConfirmDeleteHeat(heat)}
                              className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive disabled:opacity-40"
                            >
                              <Trash2 className="h-5 w-5" />
                            </button>
                          </div>
                        </div>

                        <ul className="space-y-2">
                          {heat.participant_registration_ids.map((regId, idx) => {
                            const p = participantMap.get(regId);
                            const isQualified = heat.qualifier_registration_ids.includes(regId);
                            const pName = p
                              ? pick(locale, p.display_name, p.display_name_hi)
                              : `#${idx + 1}`;
                            const pVillage = p
                              ? pick(locale, p.village_unit, p.village_unit_hi)
                              : "";
                            return (
                              <li
                                key={`${heat.id}-${regId}`}
                                className={`flex flex-col gap-2 rounded-xl border p-3 sm:flex-row sm:items-center sm:justify-between ${
                                  isQualified
                                    ? "border-emerald-400 bg-emerald-50/70 dark:border-emerald-700 dark:bg-emerald-950/30"
                                    : "border-border bg-background"
                                }`}
                              >
                                <div className="min-w-0">
                                  <div className="break-words text-base font-semibold">
                                    <span className="mr-1.5 text-muted-foreground tabular-nums">
                                      {idx + 1}.
                                    </span>
                                    {pName}
                                  </div>
                                  {pVillage ? (
                                    <div className="break-words text-base text-muted-foreground">
                                      {pVillage}
                                    </div>
                                  ) : null}
                                </div>

                                <div className="flex flex-wrap items-center gap-2">
                                  <button
                                    type="button"
                                    onClick={() => void handleToggleQualifier(heat, regId)}
                                    className={`inline-flex min-h-12 flex-1 items-center justify-center gap-1.5 rounded-lg border px-4 text-base font-bold transition sm:flex-none ${
                                      isQualified
                                        ? "border-emerald-700 bg-emerald-700 text-white"
                                        : "border-border bg-card text-foreground hover:bg-secondary"
                                    }`}
                                  >
                                    <Check className="h-4 w-4 shrink-0" />
                                    {isQualified ? t("qualifiedBadge") : t("markQualified")}
                                  </button>

                                  {otherHeats.length > 0 && (
                                    <select
                                      aria-label={t("moveToHeat")}
                                      defaultValue=""
                                      onChange={(e) => {
                                        const toId = e.target.value;
                                        e.target.value = "";
                                        void handleMoveParticipant(heat, toId, regId);
                                      }}
                                      className="min-h-12 rounded-lg border border-input bg-card px-2.5 text-base"
                                    >
                                      <option value="">{t("moveToHeat")}</option>
                                      {otherHeats.map((oh) => (
                                        <option key={oh.id} value={oh.id}>
                                          {(oh.label ?? "").trim() ||
                                            `${t("heatNumberLabel")} ${oh.heat_number}`}
                                        </option>
                                      ))}
                                    </select>
                                  )}
                                </div>
                              </li>
                            );
                          })}
                        </ul>

                        <label className="block space-y-1 pt-1">
                          <span className="text-base text-muted-foreground">
                            {t("heatNotesLabel")}
                          </span>
                          <input
                            type="text"
                            maxLength={300}
                            defaultValue={heat.notes ?? ""}
                            onBlur={(e) => {
                              const nextNote = e.target.value.trim();
                              if (nextNote !== (heat.notes ?? "")) {
                                void persistHeatPatch(heat, { notes: nextNote });
                              }
                            }}
                            placeholder={t("heatNotesPlaceholder")}
                            className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base"
                          />
                        </label>
                      </article>
                    );
                  })}

                  {/* Advance qualifiers panel */}
                  <div className="space-y-3 rounded-2xl border border-dashed border-primary/50 bg-accent/30 p-4">
                    <div>
                      <h3 className="font-heading text-lg font-bold">{t("advanceTitle")}</h3>
                      <p className="text-base text-muted-foreground">{t("advanceHint")}</p>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <label className="flex min-h-12 cursor-pointer items-center gap-2.5 text-base font-semibold">
                        <input
                          type="checkbox"
                          checked={advanceAsFinal}
                          onChange={(e) => setAdvanceAsFinal(e.target.checked)}
                          className="h-5 w-5 rounded border-input"
                        />
                        <span>{t("advanceAsFinalLabel")}</span>
                      </label>
                      {!advanceAsFinal && (
                        <label className="space-y-1">
                          <span className="text-base font-semibold">
                            {t("advanceHeatSizeLabel")}
                          </span>
                          <input
                            type="number"
                            min={1}
                            max={100}
                            value={advanceHeatSize}
                            onChange={(e) => setAdvanceHeatSize(e.target.value)}
                            className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base tabular-nums"
                          />
                        </label>
                      )}
                      <label className="space-y-1 sm:col-span-2">
                        <span className="sr-only">
                          {t("advanceLabelPlaceholder")}
                        </span>
                        <input
                          type="text"
                          maxLength={80}
                          value={advanceLabel}
                          onChange={(e) => setAdvanceLabel(e.target.value)}
                          placeholder={t("advanceLabelPlaceholder")}
                          className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base"
                        />
                      </label>
                    </div>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleAdvanceRound(round.roundNumber)}
                      className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-lg bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50 sm:w-auto"
                    >
                      <ArrowRight className="h-5 w-5 shrink-0" />
                      {busy
                        ? t("advancing")
                        : advanceAsFinal
                          ? t("advanceButton")
                          : t("advanceNextRoundButton")}
                    </button>
                  </div>
                </section>
              );
            })
          )}
        </div>
      )}

      {/* Confirm delete heat dialog */}
      {confirmDeleteHeat && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">
              {t("confirmDeleteHeat", {
                label:
                  (confirmDeleteHeat.label ?? "").trim() ||
                  `${t("heatNumberLabel")} ${confirmDeleteHeat.heat_number}`,
              })}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void handleDeleteHeatConfirmed()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 text-base font-bold text-white"
              >
                {t("deleteHeat")}
              </button>
              <button
                type="button"
                onClick={() => setConfirmDeleteHeat(null)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
