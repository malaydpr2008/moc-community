"use client";

import { Award, Check, Plus, Search, Trash2, WifiOff, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useReplyError } from "@/components/domain/events/use-reply-error";
import { orOffline } from "@/lib/connection";
import { clearCategoryPodium, fetchCategoryDetail, fetchCategoryPodium } from "@/lib/events/api";
import { syncRejectionReply } from "@/lib/events/reply-code";
import {
  localDb,
  type LocalCategoryPodiumPlaceRecord,
} from "@/lib/offline/db";
import { dismissRejectedMutation, enqueueCategoryPodiumSave, runSyncNow } from "@/lib/offline/sync-client";
import { cn } from "@/lib/utils";
import { pick } from "@/lib/pick";
import { LoadingBox } from "@/components/ui/loading-box";

export interface PodiumParticipantOption {
  id: string;
  display_name: string;
  display_name_hi?: string | null;
  village_unit?: string | null;
  village_unit_hi?: string | null;
  status?: string;
  serial_no?: number;
}

interface PodiumSlotDraft {
  key: string;
  rank: 1 | 2 | 3;
  registration_id: string;
  result_note: string;
}

const MAX_PER_RANK = 4;
const MAX_TOTAL_PLACES = 12;

let draftKeySeq = 0;
function nextDraftKey(rank: 1 | 2 | 3): string {
  draftKeySeq += 1;
  return `slot-${rank}-${draftKeySeq}`;
}

function makeDefaultSlots(
  places: ReadonlyArray<{ rank: number; registration_id: string; result_note?: string | null }>,
): PodiumSlotDraft[] {
  const byRank: Record<1 | 2 | 3, PodiumSlotDraft[]> = { 1: [], 2: [], 3: [] };
  for (const p of places) {
    if (p.rank !== 1 && p.rank !== 2 && p.rank !== 3) continue;
    if (!p.registration_id) continue;
    if (byRank[p.rank].length >= MAX_PER_RANK) continue;
    byRank[p.rank].push({
      key: nextDraftKey(p.rank),
      rank: p.rank,
      registration_id: p.registration_id,
      result_note: p.result_note ?? "",
    });
  }
  const result: PodiumSlotDraft[] = [];
  for (const rank of [1, 2, 3] as const) {
    if (byRank[rank].length > 0) {
      result.push(...byRank[rank]);
    } else {
      result.push({
        key: nextDraftKey(rank),
        rank,
        registration_id: "",
        result_note: "",
      });
    }
  }
  return result;
}

function matchesSearch(
  entry: PodiumParticipantOption,
  rawQuery: string,
): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const hay = [
    entry.display_name,
    entry.display_name_hi ?? "",
    entry.village_unit ?? "",
    entry.village_unit_hi ?? "",
    entry.serial_no !== undefined ? `#${entry.serial_no} ${entry.serial_no}` : "",
  ]
    .join(" ")
    .toLowerCase();
  return hay.includes(q);
}

/**
 * Spec 022 FR-006 + Spec 030 US2: pick 1st, 2nd, and 3rd-place winners (with optional
 * tied ranks up to 4 per rank / 12 total, optional 2nd/3rd, and optional result remark)
 * using a searchable bilingual picker. Saves offline-first to Dexie + `sync_outbox`.
 */
/** Three lines, one for each place. What is asked rarely, a remark or a shared place, opens with a tap. */
function PlainPlaces({
  slots,
  nameOf,
  rankLabel,
  full,
  onPick,
  onRemove,
  onNote,
  onShare,
}: {
  slots: readonly PodiumSlotDraft[];
  nameOf: (id: string) => { name: string; village: string } | null;
  rankLabel: (rank: 1 | 2 | 3) => string;
  full: boolean;
  onPick: (key: string) => void;
  onRemove: (key: string) => void;
  onNote: (key: string, note: string) => void;
  onShare: (rank: 1 | 2 | 3) => void;
}) {
  const t = useTranslations("quickPodium");
  const [notes, setNotes] = useState(false);
  const [sharing, setSharing] = useState(false);
  const showNotes = notes || slots.some((s) => s.result_note);
  const line = "inline-flex min-h-12 items-center justify-center gap-2 rounded-[10px] border border-stone-400 bg-card px-4 text-base font-bold hover:border-primary dark:border-stone-600";
  return (
    <div className="space-y-3">
      <ul className="divide-y divide-border border-y border-border">
        {slots.map((slot) => {
          const who = slot.registration_id ? nameOf(slot.registration_id) : null;
          const shared = slots.filter((s) => s.rank === slot.rank).length > 1;
          return (
            <li key={slot.key} className="space-y-2 py-3">
              <div className="flex items-center gap-3">
                <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] bg-secondary text-lg font-bold" aria-label={rankLabel(slot.rank)}>
                  {slot.rank}
                </span>
                <div className="min-w-0 flex-1">
                  <strong className={cn("block break-words text-[17px] leading-6", !who && "font-normal text-muted-foreground")}>{who?.name ?? t("nobodyYet")}</strong>
                  {who?.village && <span className="block break-words text-muted-foreground">{who.village}</span>}
                </div>
                <button type="button" className={line} aria-label={`${t(who ? "changeName" : "chooseName")}: ${rankLabel(slot.rank)}`} onClick={() => onPick(slot.key)}>
                  {t(who ? "changeName" : "chooseName")}
                </button>
                {shared && (
                  <button type="button" aria-label={t("removeWinner")} onClick={() => onRemove(slot.key)} className={cn(line, "w-12 shrink-0 px-0")}>
                    <X className="h-5 w-5" aria-hidden="true" />
                  </button>
                )}
              </div>
              {showNotes && (
                <input
                  type="text"
                  maxLength={120}
                  value={slot.result_note}
                  onChange={(e) => onNote(slot.key, e.target.value)}
                  aria-label={`${t("resultNoteLabel")}: ${rankLabel(slot.rank)}`}
                  placeholder={t("resultNotePlaceholder")}
                  className="min-h-12 w-full rounded-[10px] border border-input bg-background px-3 text-base sm:ml-[52px] sm:w-[calc(100%-52px)]"
                />
              )}
            </li>
          );
        })}
      </ul>
      {sharing && (
        <div role="group" aria-label={t("shareWhich")} className="space-y-2 rounded-xl bg-secondary p-3.5">
          <p className="font-semibold">{t("shareWhich")}</p>
          <div className="flex flex-wrap gap-2.5">
            {([1, 2, 3] as const).map((rank) => (
              <button
                key={rank}
                type="button"
                className={line}
                onClick={() => {
                  onShare(rank);
                  setSharing(false);
                }}
              >
                {rankLabel(rank)}
              </button>
            ))}
          </div>
        </div>
      )}
      <div className="flex flex-wrap gap-2.5">
        {!full && (
          <button type="button" aria-expanded={sharing} className={line} onClick={() => setSharing((v) => !v)}>
            {t("sharedPlace")}
          </button>
        )}
        {!showNotes && (
          <button type="button" className={line} onClick={() => setNotes(true)}>
            {t("addRemark")}
          </button>
        )}
      </div>
    </div>
  );
}

export function QuickPodiumPanel({
  categoryId,
  listName,
  onChanged,
  initialEntries,
  initialBaseVersion,
  plain = false,
  suggested,
}: {
  categoryId: string;
  listName: string;
  onChanged?: () => void | Promise<void>;
  /** Optional pre-loaded participants (used when offline inside DirectPodiumScorer). */
  initialEntries?: PodiumParticipantOption[];
  /** Optional known EventCategory.version for offline base_version tracking. */
  initialBaseVersion?: number;
  /** On the page of the game, which has its own title. */
  plain?: boolean;
  /** Places worked out from the marks: filled in once, when nobody has been chosen yet. */
  suggested?: ReadonlyArray<{ rank: number; registration_id: string }>;
}) {
  const t = useTranslations("quickPodium");
  const replyError = useReplyError();
  const locale = useLocale();

  const [entries, setEntries] = useState<PodiumParticipantOption[]>(initialEntries ?? []);
  const [slots, setSlots] = useState<PodiumSlotDraft[]>(() => makeDefaultSlots([]));
  // Not a state: a new version must not start the loading again, which sets the version itself.
  const baseVersion = useRef<number>(initialBaseVersion ?? 1);
  const [published, setPublished] = useState(false);
  const [isOffline, setIsOffline] = useState(
    typeof navigator !== "undefined" ? !navigator.onLine : false,
  );
  const [hasQueuedEdit, setHasQueuedEdit] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  // Spec 030 T026: changing a podium that is already public asks first (true = re-publish).
  const [confirmPublishedSave, setConfirmPublishedSave] = useState<boolean | null>(null);
  // The game is not live: an organizer may save all the same, but is asked first (true = publish).
  const [confirmNotLive, setConfirmNotLive] = useState<boolean | null>(null);
  const [activePickerKey, setActivePickerKey] = useState<string | null>(null);
  const [pickerSearch, setPickerSearch] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    const updateOnline = () => setIsOffline(!navigator.onLine);
    window.addEventListener("online", updateOnline);
    window.addEventListener("offline", updateOnline);
    return () => {
      window.removeEventListener("online", updateOnline);
      window.removeEventListener("offline", updateOnline);
    };
  }, []);

  useEffect(() => {
    if (initialEntries && initialEntries.length > 0) {
      setEntries(initialEntries);
    }
  }, [initialEntries]);

  useEffect(() => {
    if (typeof initialBaseVersion === "number" && initialBaseVersion > 0) {
      baseVersion.current = initialBaseVersion;
    }
  }, [initialBaseVersion]);

  const loadLocal = useCallback(async () => {
    try {
      const [localCat, localRegs, localPod, pendingCount] = await Promise.all([
        localDb.categories.get(categoryId),
        localDb.registrations.where("category_id").equals(categoryId).toArray(),
        localDb.category_podiums.get(categoryId),
        localDb.sync_outbox
          .where("status")
          .anyOf("QUEUED", "RETRYING")
          .filter((i) => i.entity_type === "CategoryPodium" && i.entity_id === categoryId)
          .count(),
      ]);

      setHasQueuedEdit(pendingCount > 0);
      if (localCat?.version && localCat.version > 0) {
        baseVersion.current = localCat.version;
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

      if (activeLocalRegs.length > 0) {
        setEntries((prev) => (prev.length > 0 && initialEntries?.length ? prev : activeLocalRegs));
      }

      if (localPod) {
        setPublished(Boolean(localPod.winners_published));
        setSlots(makeDefaultSlots(localPod.podium_places ?? []));
        if (localPod.version && localPod.version > 0) {
          baseVersion.current = localPod.version;
        }
        return { hadPending: pendingCount > 0, hadLocalPod: true };
      }
      return { hadPending: pendingCount > 0, hadLocalPod: false };
    } catch {
      return { hadPending: false, hadLocalPod: false };
    }
  }, [categoryId, initialEntries]);

  const load = useCallback(async () => {
    const localState = await loadLocal();
    const onlineNow = typeof navigator === "undefined" ? true : navigator.onLine;
    setIsOffline(!onlineNow);
    if (!onlineNow) {
      setLoading(false);
      return;
    }

    const [detailRes, podRes] = await Promise.all([
      orOffline(fetchCategoryDetail(categoryId)),
      orOffline(fetchCategoryPodium(categoryId)),
    ]);
    if (detailRes.status === 0 || podRes.status === 0) {
      // The phone has signal but the site cannot be reached (for example a power cut at the
      // server): keep working from the copy saved on this device.
      setIsOffline(true);
      setLoading(false);
      return;
    }

    if (detailRes.ok && detailRes.data) {
      const detailObj = detailRes.data as unknown as Record<string, unknown>;
      if (typeof detailObj.version === "number" && detailObj.version > 0) {
        baseVersion.current = detailObj.version;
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
      setEntries(active);
    }

    if (podRes.ok && podRes.data && !localState.hadPending) {
      const podData = podRes.data as unknown as {
        places?: Array<{
          rank: number;
          registration_id: string;
          name?: string;
          avatar_url?: string | null;
          result_note?: string | null;
        }>;
        winners_published?: boolean;
        category_version?: number;
      };
      setPublished(Boolean(podData.winners_published));
      const places = podData.places ?? [];
      setSlots(makeDefaultSlots(places));
      if (typeof podData.category_version === "number" && podData.category_version > 0) {
        baseVersion.current = podData.category_version;
      }
      try {
        await localDb.category_podiums.put({
          category_id: categoryId,
          podium_places: places
            .filter((p) => p.rank === 1 || p.rank === 2 || p.rank === 3)
            .map((p) => ({
              rank: p.rank as 1 | 2 | 3,
              registration_id: p.registration_id,
              name: p.name,
              avatar_url: p.avatar_url ?? null,
              result_note: p.result_note ?? "",
            })),
          winners_published: Boolean(podData.winners_published),
          version: podData.category_version ?? baseVersion.current,
          updated_at: new Date().toISOString(),
        });
      } catch {
        // Ignore cache write errors in restricted storage modes
      }
    }

    setLoading(false);
  }, [categoryId, loadLocal]);

  useEffect(() => {
    setLoading(true);
    void load();
  }, [load]);

  const filledIn = useRef(false);
  useEffect(() => {
    if (loading || filledIn.current || !suggested?.length) return;
    filledIn.current = true;
    if (!published) setSlots((now) => (now.some((s) => s.registration_id) ? now : makeDefaultSlots(suggested)));
  }, [loading, published, suggested]);

  const entryMap = useMemo(() => {
    const map = new Map<string, PodiumParticipantOption>();
    for (const e of entries) map.set(e.id, e);
    return map;
  }, [entries]);

  const selectedIds = useMemo(() => {
    const set = new Set<string>();
    for (const s of slots) {
      if (s.registration_id) set.add(s.registration_id);
    }
    return set;
  }, [slots]);

  const rankLabel = (rank: 1 | 2 | 3): string => {
    if (rank === 1) return t("first");
    if (rank === 2) return t("second");
    return t("third");
  };

  const addTiedSlot = (rank: 1 | 2 | 3) => {
    setError(null);
    const sameRank = slots.filter((s) => s.rank === rank);
    if (sameRank.length >= MAX_PER_RANK) {
      setError(t("maxTiedReached"));
      return;
    }
    if (slots.length >= MAX_TOTAL_PLACES) {
      setError(t("maxTotalReached"));
      return;
    }
    const newSlot: PodiumSlotDraft = {
      key: nextDraftKey(rank),
      rank,
      registration_id: "",
      result_note: "",
    };
    const next: PodiumSlotDraft[] = [];
    let inserted = false;
    for (let i = 0; i < slots.length; i += 1) {
      next.push(slots[i]!);
      const isLastOfRank =
        slots[i]!.rank === rank && (i === slots.length - 1 || slots[i + 1]!.rank !== rank);
      if (isLastOfRank && !inserted) {
        next.push(newSlot);
        inserted = true;
      }
    }
    if (!inserted) next.push(newSlot);
    setSlots(next);
  };

  const removeSlot = (key: string) => {
    const target = slots.find((s) => s.key === key);
    if (!target) return;
    const sameRank = slots.filter((s) => s.rank === target.rank);
    if (sameRank.length <= 1) {
      setSlots((prev) =>
        prev.map((s) =>
          s.key === key ? { ...s, registration_id: "", result_note: "" } : s,
        ),
      );
      return;
    }
    setSlots((prev) => prev.filter((s) => s.key !== key));
  };

  const updateSlot = (key: string, patch: Partial<PodiumSlotDraft>) => {
    setSlots((prev) => prev.map((s) => (s.key === key ? { ...s, ...patch } : s)));
  };

  const handleSave = async (publish: boolean, confirmed = false, notLive = false) => {
    const filled = slots.filter((s) => Boolean(s.registration_id));
    if (filled.length === 0) {
      setError(t("pickAtLeastOne"));
      return;
    }
    const ids = filled.map((p) => p.registration_id);
    if (new Set(ids).size !== ids.length) {
      setError(t("duplicateWinner"));
      return;
    }
    if (filled.length > MAX_TOTAL_PLACES) {
      setError(t("maxTotalReached"));
      return;
    }
    if (published && !confirmed) {
      setError(null);
      setConfirmPublishedSave(publish);
      return;
    }
    setConfirmPublishedSave(null);
    setConfirmNotLive(null);

    const podiumPlaces: LocalCategoryPodiumPlaceRecord[] = filled.map((p) => {
      const entry = entryMap.get(p.registration_id);
      return {
        rank: p.rank,
        registration_id: p.registration_id,
        name: entry ? pick(locale, entry.display_name, entry.display_name_hi) : undefined,
        result_note: p.result_note.trim().slice(0, 120),
      };
    });

    setBusy(true);
    setError(null);
    setNotice(null);

    const before = published;
    try {
      const queued = await enqueueCategoryPodiumSave({
        categoryId,
        baseVersion: baseVersion.current,
        podiumPlaces,
        winnersPublished: publish,
        summary: `Podium (${listName})`,
        overrideNotLive: notLive,
      });
      setPublished(publish);
      setHasQueuedEdit(true);

      if (typeof navigator !== "undefined" && !navigator.onLine) {
        setIsOffline(true);
        setNotice(t("queuedOffline"));
        setBusy(false);
        await onChanged?.();
        return;
      }

      // The podium is already saved on this device; if the site cannot be reached it syncs later.
      const syncOutcome = await runSyncNow().catch(() => null);
      if (!syncOutcome) {
        setIsOffline(true);
        setNotice(t("queuedOffline"));
        await onChanged?.();
        return;
      }
      const rejected = syncOutcome.rejected.find(
        (r) => r.entity_type === "CategoryPodium" && r.entity_id === categoryId,
      );
      if (rejected) {
        // Refused is not waiting: what was public before is public still.
        setPublished(before);
        setHasQueuedEdit(false);
        if (rejected.error_code === "activity_not_live_confirm_override") {
          await dismissRejectedMutation(queued.mutation_id);
          setConfirmNotLive(publish);
          return;
        }
        setError(replyError(syncRejectionReply(rejected), t("saveError")));
        setBusy(false);
        return;
      }

      const stillPending = await localDb.sync_outbox
        .where("status")
        .anyOf("QUEUED", "RETRYING")
        .filter((i) => i.entity_type === "CategoryPodium" && i.entity_id === categoryId)
        .count();
      setHasQueuedEdit(stillPending > 0);
      if (stillPending > 0 || !syncOutcome.pulled) {
        setNotice(t("queuedOffline"));
      } else {
        const refreshed = await localDb.category_podiums.get(categoryId);
        if (refreshed?.version) baseVersion.current = refreshed.version;
        setNotice(publish ? t("publishedNote") : t("draftSavedNote"));
      }
      await onChanged?.();
    } catch {
      setError(t("saveError"));
    } finally {
      setBusy(false);
    }
  };

  const handleClear = async () => {
    setConfirmClear(false);
    if (typeof navigator !== "undefined" && !navigator.onLine) {
      setError(t("offlineStatus"));
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await orOffline(clearCategoryPodium(categoryId));
    setBusy(false);
    if (!res.ok) {
      setError(replyError(res, t("saveError")));
      return;
    }
    setSlots(makeDefaultSlots([]));
    setPublished(false);
    setHasQueuedEdit(false);
    try {
      await localDb.category_podiums.delete(categoryId);
    } catch {
      // Ignore cache delete errors
    }
    setNotice(t("clearedNote"));
    await onChanged?.();
  };

  const activePickerSlot = activePickerKey
    ? slots.find((s) => s.key === activePickerKey) ?? null
    : null;

  const filteredPickerEntries = useMemo(() => {
    return entries.filter((e) => matchesSearch(e, pickerSearch));
  }, [entries, pickerSearch]);

  if (loading) {
    return <LoadingBox className="h-40 rounded-xl bg-muted" />;
  }

  return (
    <section className={cn("max-w-full space-y-4 overflow-hidden", !plain && "rounded-2xl border border-border bg-card p-4 sm:p-5")}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className={cn("min-w-0", plain && "hidden")}>
          <h3 className="flex flex-wrap items-center gap-2 font-heading text-lg font-bold break-words">
            <Award className="h-5 w-5 shrink-0 text-amber-500" />
            <span>{listName}</span>
          </h3>
          <p className="mt-0.5 text-base text-muted-foreground">{t("hint")}</p>
          <p className="text-base text-muted-foreground">{t("optionalPlaceHint")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {(isOffline || hasQueuedEdit) && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-100 px-3 py-1 text-base font-semibold text-amber-950 dark:bg-amber-950/60 dark:text-amber-200">
              <WifiOff className="h-4 w-4 shrink-0" />
              {t("queuedOffline")}
            </span>
          )}
          {published && (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-3 py-1 text-base font-bold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
              <Check className="h-4 w-4" />
              {t("publishedBadge")}
            </span>
          )}
        </div>
      </div>

      {entries.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-4 text-base text-muted-foreground">
          {t("noEntries")}
        </p>
      ) : (
        <div className="space-y-4">
          {plain ? (
            <PlainPlaces
              slots={slots}
              nameOf={(id) => {
                const e = entryMap.get(id);
                return e ? { name: pick(locale, e.display_name, e.display_name_hi), village: pick(locale, e.village_unit, e.village_unit_hi) } : null;
              }}
              rankLabel={rankLabel}
              full={slots.length >= MAX_TOTAL_PLACES}
              onPick={(key) => {
                setPickerSearch("");
                setActivePickerKey(key);
              }}
              onRemove={removeSlot}
              onNote={(key, result_note) => updateSlot(key, { result_note })}
              onShare={addTiedSlot}
            />
          ) : ([1, 2, 3] as const).map((rank) => {
            const rankSlots = slots.filter((s) => s.rank === rank);
            const canAddMore =
              rankSlots.length < MAX_PER_RANK && slots.length < MAX_TOTAL_PLACES;

            return (
              <div
                key={`rank-group-${rank}`}
                className="space-y-3 rounded-xl border border-border bg-secondary/20 p-3 sm:p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-base font-bold text-foreground">
                    {rankLabel(rank)}
                  </h4>
                  {canAddMore && (
                    <button
                      type="button"
                      onClick={() => addTiedSlot(rank)}
                      className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-3 text-base font-semibold text-foreground hover:bg-secondary"
                    >
                      <Plus className="h-4 w-4 shrink-0" />
                      {t("addTiedWinner")}
                    </button>
                  )}
                </div>

                <div className="space-y-3">
                  {rankSlots.map((slot, idx) => {
                    const selectedEntry = slot.registration_id
                      ? entryMap.get(slot.registration_id)
                      : undefined;
                    const displayLabel = selectedEntry
                      ? pick(locale, selectedEntry.display_name, selectedEntry.display_name_hi)
                      : "";
                    const villageLabel = selectedEntry
                      ? pick(locale, selectedEntry.village_unit, selectedEntry.village_unit_hi)
                      : "";

                    return (
                      <div
                        key={slot.key}
                        className="space-y-2 rounded-xl border border-border bg-card p-3"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <button
                            type="button"
                            onClick={() => {
                              setPickerSearch("");
                              setActivePickerKey(slot.key);
                            }}
                            className="flex min-h-12 min-w-0 flex-1 items-center justify-between gap-2 rounded-lg border border-input bg-background px-3 py-2 text-left text-base"
                          >
                            <span className="min-w-0 truncate">
                              {displayLabel ? (
                                <>
                                  <span className="font-semibold text-foreground">
                                    {displayLabel}
                                  </span>
                                  {idx > 0 ? (
                                    <span className="ml-1.5 text-muted-foreground">
                                      {t("tiedSuffix")}
                                    </span>
                                  ) : null}
                                  {villageLabel ? (
                                    <span className="ml-1.5 text-muted-foreground">
                                      · {villageLabel}
                                    </span>
                                  ) : null}
                                </>
                              ) : (
                                <span className="text-muted-foreground">
                                  {t("selectParticipant")}
                                </span>
                              )}
                            </span>
                            <Search className="h-5 w-5 shrink-0 text-muted-foreground" />
                          </button>

                          {(selectedEntry || rankSlots.length > 1) && (
                            <button
                              type="button"
                              aria-label={
                                rankSlots.length > 1
                                  ? t("removeWinner")
                                  : t("clearParticipant")
                              }
                              onClick={() => removeSlot(slot.key)}
                              className="inline-flex min-h-12 min-w-12 shrink-0 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive"
                            >
                              <X className="h-5 w-5" />
                            </button>
                          )}
                        </div>

                        <label className="block space-y-1">
                          <span className="text-base text-muted-foreground">
                            {t("resultNoteLabel")}
                          </span>
                          <input
                            type="text"
                            maxLength={120}
                            value={slot.result_note}
                            onChange={(e) =>
                              updateSlot(slot.key, { result_note: e.target.value })
                            }
                            placeholder={t("resultNotePlaceholder")}
                            className="min-h-12 w-full rounded-lg border border-input bg-background px-3 text-base"
                          />
                        </label>
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive"
        >
          {error}
        </p>
      )}
      {notice && (
        <p
          role="status"
          className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
        >
          {notice}
        </p>
      )}

      {entries.length > 0 && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleSave(true)}
            className="inline-flex min-h-12 flex-1 items-center justify-center gap-2 rounded-[10px] bg-foreground px-5 text-base font-bold text-background disabled:opacity-50 sm:flex-none"
          >
            <Check className="h-5 w-5 shrink-0" />
            {t("saveAndPublish")}
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleSave(false)}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold text-foreground disabled:opacity-50"
          >
            {t("saveDraft")}
          </button>
          {published && (
            <button
              type="button"
              disabled={busy || isOffline}
              onClick={() => setConfirmClear(true)}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border px-4 text-base font-semibold text-muted-foreground hover:border-destructive hover:text-destructive disabled:opacity-50"
            >
              <Trash2 className="h-4 w-4 shrink-0" />
              {t("clear")}
            </button>
          )}
        </div>
      )}

      {/* Searchable bilingual participant picker dialog */}
      {activePickerSlot && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-0 sm:items-center sm:p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="flex max-h-[85vh] w-full max-w-lg flex-col rounded-t-2xl bg-card p-4 shadow-xl sm:rounded-2xl sm:p-5">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h4 className="font-heading text-lg font-bold">
                {rankLabel(activePickerSlot.rank)}
              </h4>
              <button
                type="button"
                onClick={() => setActivePickerKey(null)}
                aria-label={t("cancel")}
                className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="relative mb-3">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground" />
              <input
                type="search"
                autoFocus
                value={pickerSearch}
                onChange={(e) => setPickerSearch(e.target.value)}
                placeholder={t("searchPlaceholder")}
                className="min-h-12 w-full rounded-lg border border-input bg-background pl-10 pr-3 text-base"
              />
            </div>

            <ul className="flex-1 space-y-1.5 overflow-y-auto pr-1">
              <li>
                <button
                  type="button"
                  onClick={() => {
                    updateSlot(activePickerSlot.key, { registration_id: "" });
                    setActivePickerKey(null);
                  }}
                  className="flex min-h-12 w-full items-center rounded-lg border border-dashed border-border px-3 text-left text-base text-muted-foreground hover:bg-secondary"
                >
                  {t("none")}
                </button>
              </li>

              {filteredPickerEntries.length === 0 ? (
                <li className="py-6 text-center text-base text-muted-foreground">
                  {t("noSearchMatches")}
                </li>
              ) : (
                filteredPickerEntries.map((entry) => {
                  const isCurrent = activePickerSlot.registration_id === entry.id;
                  const takenElsewhere = !isCurrent && selectedIds.has(entry.id);
                  const primaryName = pick(locale, entry.display_name, entry.display_name_hi);
                  const village = pick(locale, entry.village_unit, entry.village_unit_hi);
                  return (
                    <li key={entry.id}>
                      <button
                        type="button"
                        disabled={takenElsewhere}
                        onClick={() => {
                          updateSlot(activePickerSlot.key, { registration_id: entry.id });
                          setActivePickerKey(null);
                        }}
                        className={`flex min-h-12 w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-base transition ${
                          isCurrent
                            ? "border-primary bg-accent font-bold text-accent-foreground"
                            : takenElsewhere
                              ? "border-border bg-muted/50 text-muted-foreground opacity-60"
                              : "border-border bg-background hover:bg-secondary"
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="break-words font-semibold">
                            {entry.serial_no ? (
                              <span className="mr-1.5 text-muted-foreground tabular-nums">
                                {t("serialLabel", { serial: entry.serial_no })}
                              </span>
                            ) : null}
                            {primaryName}
                          </div>
                          {village ? (
                            <div className="break-words text-base text-muted-foreground">
                              {village}
                            </div>
                          ) : null}
                        </div>
                        {isCurrent && <Check className="h-5 w-5 shrink-0 text-primary" />}
                      </button>
                    </li>
                  );
                })
              )}
            </ul>
          </div>
        </div>
      )}

      {confirmPublishedSave !== null && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">
              {confirmPublishedSave
                ? t("confirmChangePublished", { list: listName })
                : t("confirmUnpublish", { list: listName })}
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleSave(confirmPublishedSave, true)}
                className={
                  confirmPublishedSave
                    ? "inline-flex min-h-12 flex-1 items-center justify-center rounded-[10px] bg-foreground px-4 text-base font-bold text-background disabled:opacity-50"
                    : "inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 text-base font-bold text-white disabled:opacity-50"
                }
              >
                {confirmPublishedSave ? t("confirmChangePublishedButton") : t("confirmUnpublishButton")}
              </button>
              <button
                type="button"
                onClick={() => setConfirmPublishedSave(null)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {confirmNotLive !== null && (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center" role="dialog" aria-modal="true" aria-labelledby="podium-not-live">
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p id="podium-not-live" className="text-base font-semibold">
              {t("confirmNotLive", { list: listName })}
            </p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleSave(confirmNotLive, true, true)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-[10px] bg-foreground px-4 text-base font-bold text-background disabled:opacity-50"
              >
                {t("confirmNotLiveButton")}
              </button>
              <button
                type="button"
                onClick={() => setConfirmNotLive(null)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-[10px] border border-stone-400 px-4 text-base font-semibold dark:border-stone-600"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}

      {confirmClear && (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md space-y-4 rounded-xl bg-card p-5 shadow-xl">
            <p className="text-base font-semibold">
              {t("confirmClear", { list: listName })}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => void handleClear()}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg bg-destructive px-4 text-base font-bold text-white"
              >
                {t("clear")}
              </button>
              <button
                type="button"
                onClick={() => setConfirmClear(false)}
                className="inline-flex min-h-12 flex-1 items-center justify-center rounded-lg border border-border px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
