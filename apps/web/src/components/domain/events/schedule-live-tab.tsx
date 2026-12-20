"use client";

import type { ActivityModule } from "@moc-community/api-client";
import {
  ArrowDown,
  ArrowUp,
  Check,
  Clock,
  Coffee,
  ExternalLink,
  Monitor,
  Play,
  Plus,
  Radio,
  Trash2,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useSync } from "@/components/domain/sync-provider";
import { Link } from "@/i18n/routing";
import {
  bootstrapSchedule,
  createScheduleBlock,
  createScheduleBreak,
  createScheduleTrack,
  deleteScheduleBlock,
  deleteScheduleBreak,
  deleteScheduleTrack,
  fetchFestivalSchedule,
  runScheduleAction,
  setModuleLiveStatus,
  updateScheduleBlock,
  type ActivityLiveStatus,
  type FestivalScheduleResponse,
  type ScheduleBlock,
  type ScheduleBreak,
  type ScheduleTrack,
} from "@/lib/events/ops-api";
import { formatScheduleClock, projectScheduleClient } from "@/lib/events/schedule";
import {
  localDb,
  type LocalScheduleBlockRecord,
  type LocalScheduleBreakRecord,
  type LocalScheduleTrackRecord,
} from "@/lib/offline/db";
import {
  enqueueModuleLiveStatus,
  enqueueScheduleBlockUpdate,
  enqueueScheduleBreakUpdate,
  enqueueScheduleTrackUpdate,
} from "@/lib/offline/sync-client";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

type ModuleWithLive = ActivityModule & {
  live_status?: ActivityLiveStatus;
  version?: number;
};

function toLocalTrack(tr: ScheduleTrack): LocalScheduleTrackRecord {
  return {
    id: tr.id,
    festival_id: tr.festival_id,
    activity_module_id: tr.activity_module_id,
    title: tr.title,
    title_hi: tr.title_hi,
    day_number: tr.day_number,
    default_item_minutes: tr.default_item_minutes,
    state: tr.state,
    planned_start_time: tr.planned_start_time,
    anchor_started_at: tr.anchor_started_at,
    active_offset_minutes: tr.active_offset_minutes,
    display_order: tr.display_order,
    version: tr.version,
    updated_at: new Date().toISOString(),
  };
}

function toLocalBlock(b: ScheduleBlock): LocalScheduleBlockRecord {
  return {
    id: b.id,
    track_id: b.track_id,
    category_id: b.category_id,
    match_id: b.match_id,
    performance_id: b.performance_id,
    order_index: b.order_index,
    title: b.title,
    title_hi: b.title_hi,
    duration_minutes: b.duration_minutes,
    state: b.state,
    actual_started_at: b.actual_started_at,
    actual_ended_at: b.actual_ended_at,
    after_break_id: b.after_break_id,
    version: b.version,
    updated_at: new Date().toISOString(),
  };
}

function toLocalBreak(br: ScheduleBreak): LocalScheduleBreakRecord {
  return {
    id: br.id,
    festival_id: br.festival_id,
    day_number: br.day_number,
    title: br.title,
    title_hi: br.title_hi,
    planned_duration_minutes: br.planned_duration_minutes,
    state: br.state,
    actual_started_at: br.actual_started_at,
    actual_resumed_at: br.actual_resumed_at,
    display_order: br.display_order,
    version: br.version,
    updated_at: new Date().toISOString(),
  };
}

/**
 * Spec 024 (T034 + T040): Parallel duration-based dynamic event-day schedule
 * management, Lunch Break live trigger, track shifts, block reorder/duration,
 * and per-activity Mark Live / End Live switches with offline outbox fallback.
 */
export function ScheduleLiveTab({
  festivalId,
  slug,
  modules,
  onFestivalChanged,
}: {
  festivalId: string;
  slug: string;
  modules: ActivityModule[];
  onFestivalChanged: () => void | Promise<void>;
}) {
  const t = useTranslations("schedule");
  const tLive = useTranslations("live");
  const locale = useLocale();
  const { isOnline, refreshLocalState } = useSync();

  const [schedule, setSchedule] = useState<FestivalScheduleResponse | null>(null);
  const [selectedDay, setSelectedDay] = useState<number>(1);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Forms & confirmations
  const [addingTrackOpen, setAddingTrackOpen] = useState(false);
  const [newTrackTitle, setNewTrackTitle] = useState("");
  const [newTrackModId, setNewTrackModId] = useState("");
  const [newTrackMinutes, setNewTrackMinutes] = useState("15");
  const [confirmDeleteTrackId, setConfirmDeleteTrackId] = useState<string | null>(null);

  const [addingBreakOpen, setAddingBreakOpen] = useState(false);
  const [newBreakTitle, setNewBreakTitle] = useState("");
  const [newBreakMinutes, setNewBreakMinutes] = useState("60");

  const [addingBlockTrackId, setAddingBlockTrackId] = useState<string | null>(null);
  const [newBlockTitle, setNewBlockTitle] = useState("");
  const [newBlockMinutes, setNewBlockMinutes] = useState("15");
  const [durationDrafts, setDurationDrafts] = useState<Record<string, string>>({});

  const loadOffline = useCallback(async () => {
    const [tracks, breaks] = await Promise.all([
      localDb.schedule_tracks.where("festival_id").equals(festivalId).toArray().catch(() => []),
      localDb.schedule_breaks.where("festival_id").equals(festivalId).toArray().catch(() => []),
    ]);
    const trackIds = tracks.map((tr) => tr.id);
    const blocks = trackIds.length
      ? await localDb.schedule_blocks.where("track_id").anyOf(trackIds).toArray().catch(() => [])
      : [];
    const blocksByTrack = new Map<string, LocalScheduleBlockRecord[]>();
    for (const b of blocks) {
      const list = blocksByTrack.get(b.track_id) ?? [];
      list.push(b);
      blocksByTrack.set(b.track_id, list);
    }
    const projected = projectScheduleClient(
      tracks.map((tr) => ({
        ...tr,
        blocks: (blocksByTrack.get(tr.id) ?? []).sort((a, b) => a.order_index - b.order_index),
      })),
      breaks,
      new Date().toISOString(),
    );
    setSchedule({
      festival: { id: festivalId, slug, title: "", title_hi: "", status: "LIVE" },
      server_now: new Date().toISOString(),
      active_break: projected.active_break as unknown as ScheduleBreak | null,
      breaks: projected.breaks as unknown as ScheduleBreak[],
      tracks: projected.tracks as unknown as ScheduleTrack[],
    });
  }, [festivalId, slug]);

  const persistSchedule = useCallback(async (data: FestivalScheduleResponse) => {
    try {
      await localDb.schedule_tracks.bulkPut(data.tracks.map(toLocalTrack));
      await localDb.schedule_breaks.bulkPut(data.breaks.map(toLocalBreak));
      const allBlocks = data.tracks.flatMap((tr) => tr.blocks.map(toLocalBlock));
      if (allBlocks.length) await localDb.schedule_blocks.bulkPut(allBlocks);
    } catch {
      // Ignore cache write errors
    }
  }, []);

  const load = useCallback(async () => {
    setError(null);
    if (isOnline) {
      const res = await fetchFestivalSchedule(slug).catch(() => null);
      if (res && res.ok && res.data) {
        setSchedule(res.data);
        void persistSchedule(res.data);
        setLoading(false);
        return;
      }
    }
    await loadOffline();
    setLoading(false);
  }, [isOnline, slug, persistSchedule, loadOffline]);

  useEffect(() => {
    void load();
  }, [load]);

  const availableDays = useMemo(() => {
    const s = new Set<number>([1]);
    for (const tr of schedule?.tracks ?? []) s.add(tr.day_number);
    for (const br of schedule?.breaks ?? []) s.add(br.day_number);
    return Array.from(s).sort((a, b) => a - b);
  }, [schedule]);

  const dayTracks = useMemo(
    () =>
      (schedule?.tracks ?? [])
        .filter((tr) => tr.day_number === selectedDay)
        .sort((a, b) => a.display_order - b.display_order),
    [schedule, selectedDay],
  );

  const dayBreaks = useMemo(
    () =>
      (schedule?.breaks ?? [])
        .filter((br) => br.day_number === selectedDay)
        .sort((a, b) => a.display_order - b.display_order),
    [schedule, selectedDay],
  );

  const activeBreak = useMemo(
    () => dayBreaks.find((br) => br.state === "ACTIVE") ?? null,
    [dayBreaks],
  );
  const firstPlannedBreak = useMemo(
    () => dayBreaks.find((br) => br.state === "PLANNED") ?? null,
    [dayBreaks],
  );

  const handleSetModuleLive = async (mod: ModuleWithLive, nextStatus: ActivityLiveStatus) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    if (!isOnline) {
      await enqueueModuleLiveStatus({
        moduleId: mod.id,
        baseVersion: mod.version ?? 0,
        liveStatus: nextStatus,
        summary: `${pickField(locale, mod, "name")}: ${nextStatus}`,
      });
      await refreshLocalState();
      setNotice(tLive("liveStatusQueued"));
      setBusy(false);
      await onFestivalChanged();
      return;
    }
    const res = await setModuleLiveStatus(mod.id, nextStatus, mod.version);
    setBusy(false);
    if (!res.ok) {
      setError(tLive("liveStatusFailed"));
      return;
    }
    setNotice(tLive("liveStatusUpdated"));
    await Promise.all([onFestivalChanged(), load()]);
  };

  const handleBootstrap = async () => {
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await bootstrapSchedule(slug, {
      day_number: selectedDay,
      default_minutes: 15,
      include_lunch: true,
    });
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(t("actionFailed"));
      return;
    }
    setSchedule(res.data);
    void persistSchedule(res.data);
    setNotice(t("bootstrappedNotice"));
  };

  const handleAction = async (
    action: "start_event" | "start_track" | "start_break" | "resume_break" | "shift_track",
    opts?: { track_id?: string; break_id?: string; delta_minutes?: number },
  ) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    const nowIso = new Date().toISOString();

    if (!isOnline) {
      try {
        if (action === "start_event") {
          for (const tr of dayTracks) {
            if (tr.state === "NOT_STARTED") {
              await enqueueScheduleTrackUpdate({
                trackId: tr.id,
                baseVersion: tr.version,
                payload: { state: "RUNNING", anchor_started_at: nowIso },
                localRecord: toLocalTrack(tr),
                summary: `Start ${tr.title}`,
              });
            }
          }
        } else if (action === "start_track" && opts?.track_id) {
          const tr = dayTracks.find((x) => x.id === opts.track_id);
          if (tr) {
            await enqueueScheduleTrackUpdate({
              trackId: tr.id,
              baseVersion: tr.version,
              payload: { state: "RUNNING", anchor_started_at: nowIso },
              localRecord: toLocalTrack(tr),
              summary: `Start ${tr.title}`,
            });
          }
        } else if (action === "shift_track" && opts?.track_id && opts.delta_minutes) {
          const tr = dayTracks.find((x) => x.id === opts.track_id);
          if (tr) {
            const nextOffset = tr.active_offset_minutes + opts.delta_minutes;
            await enqueueScheduleTrackUpdate({
              trackId: tr.id,
              baseVersion: tr.version,
              payload: { active_offset_minutes: nextOffset },
              localRecord: toLocalTrack(tr),
              summary: `Shift ${tr.title} ${opts.delta_minutes}m`,
            });
          }
        } else if (action === "start_break" && opts?.break_id) {
          const br = dayBreaks.find((x) => x.id === opts.break_id);
          if (br) {
            await enqueueScheduleBreakUpdate({
              breakId: br.id,
              baseVersion: br.version,
              payload: { state: "ACTIVE", actual_started_at: nowIso },
              localRecord: toLocalBreak(br),
              summary: `Start ${br.title}`,
            });
          }
        } else if (action === "resume_break" && opts?.break_id) {
          const br = dayBreaks.find((x) => x.id === opts.break_id);
          if (br) {
            await enqueueScheduleBreakUpdate({
              breakId: br.id,
              baseVersion: br.version,
              payload: { state: "RESUMED", actual_resumed_at: nowIso },
              localRecord: toLocalBreak(br),
              summary: `Resume ${br.title}`,
            });
          }
        }
        await refreshLocalState();
        await loadOffline();
        setNotice(t("queuedOffline"));
      } catch {
        setError(t("actionFailed"));
      } finally {
        setBusy(false);
      }
      return;
    }

    const res = await runScheduleAction(slug, {
      action,
      day_number: selectedDay,
      ...(opts?.track_id ? { track_id: opts.track_id } : {}),
      ...(opts?.break_id ? { break_id: opts.break_id } : {}),
      ...(opts?.delta_minutes !== undefined ? { delta_minutes: opts.delta_minutes } : {}),
    });
    setBusy(false);
    if (!res.ok || !res.data) {
      setError(t("actionFailed"));
      return;
    }
    setSchedule(res.data);
    void persistSchedule(res.data);
    setNotice(t("actionDone"));
  };

  const handleCreateTrack = async () => {
    const title = newTrackTitle.trim();
    const mins = Math.max(1, Math.min(360, Number(newTrackMinutes) || 15));
    if (!title) return;
    setBusy(true);
    setError(null);
    const res = await createScheduleTrack(slug, {
      title,
      activity_module_id: newTrackModId || null,
      day_number: selectedDay,
      default_item_minutes: mins,
      display_order: dayTracks.length,
    });
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    setAddingTrackOpen(false);
    setNewTrackTitle("");
    setNewTrackModId("");
    setNewTrackMinutes("15");
    setNotice(t("actionDone"));
    await load();
  };

  const handleDeleteTrack = async (trackId: string) => {
    setConfirmDeleteTrackId(null);
    setBusy(true);
    setError(null);
    const res = await deleteScheduleTrack(trackId);
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    setNotice(t("actionDone"));
    await load();
  };

  const handleCreateBreak = async () => {
    const title = newBreakTitle.trim() || t("breakTitleDefault");
    const mins = Math.max(5, Math.min(240, Number(newBreakMinutes) || 60));
    setBusy(true);
    setError(null);
    const res = await createScheduleBreak(slug, {
      title,
      day_number: selectedDay,
      planned_duration_minutes: mins,
      display_order: dayBreaks.length,
    });
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    setAddingBreakOpen(false);
    setNewBreakTitle("");
    setNewBreakMinutes("60");
    setNotice(t("actionDone"));
    await load();
  };

  const handleDeleteBreak = async (breakId: string) => {
    setBusy(true);
    setError(null);
    const res = await deleteScheduleBreak(breakId);
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    setNotice(t("actionDone"));
    await load();
  };

  const handleCreateBlock = async (track: ScheduleTrack) => {
    const title = newBlockTitle.trim();
    const mins = Math.max(1, Math.min(360, Number(newBlockMinutes) || track.default_item_minutes));
    if (!title) return;
    setBusy(true);
    setError(null);
    const res = await createScheduleBlock(track.id, {
      title,
      duration_minutes: mins,
      order_index: track.blocks.length,
    });
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    setAddingBlockTrackId(null);
    setNewBlockTitle("");
    setNewBlockMinutes(String(track.default_item_minutes));
    setNotice(t("actionDone"));
    await load();
  };

  const handleUpdateBlockDuration = async (block: ScheduleBlock) => {
    const raw = durationDrafts[block.id];
    if (raw === undefined) return;
    const mins = Number(raw);
    if (!Number.isInteger(mins) || mins < 1 || mins > 360 || mins === block.duration_minutes) {
      setDurationDrafts((prev) => {
        const next = { ...prev };
        delete next[block.id];
        return next;
      });
      return;
    }
    setBusy(true);
    setError(null);
    if (!isOnline) {
      await enqueueScheduleBlockUpdate({
        blockId: block.id,
        baseVersion: block.version,
        payload: { duration_minutes: mins },
        localRecord: toLocalBlock(block),
        summary: `${block.title}: ${mins}m`,
      });
      await refreshLocalState();
      await loadOffline();
      setNotice(t("queuedOffline"));
      setBusy(false);
      return;
    }
    const res = await updateScheduleBlock(block.id, { duration_minutes: mins });
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    setDurationDrafts((prev) => {
      const next = { ...prev };
      delete next[block.id];
      return next;
    });
    setNotice(t("actionDone"));
    await load();
  };

  const handleMoveBlock = async (
    track: ScheduleTrack,
    index: number,
    direction: -1 | 1,
  ) => {
    const sorted = [...track.blocks].sort((a, b) => a.order_index - b.order_index);
    const targetIdx = index + direction;
    if (targetIdx < 0 || targetIdx >= sorted.length) return;
    const a = sorted[index];
    const b = sorted[targetIdx];
    const nextOrderA = b.order_index;
    const nextOrderB = a.order_index === b.order_index ? index : a.order_index;

    setBusy(true);
    setError(null);
    if (!isOnline) {
      await enqueueScheduleBlockUpdate({
        blockId: a.id,
        baseVersion: a.version,
        payload: { order_index: nextOrderA },
        localRecord: toLocalBlock(a),
        summary: `Reorder ${a.title}`,
      });
      await enqueueScheduleBlockUpdate({
        blockId: b.id,
        baseVersion: b.version,
        payload: { order_index: nextOrderB },
        localRecord: toLocalBlock(b),
        summary: `Reorder ${b.title}`,
      });
      await refreshLocalState();
      await loadOffline();
      setNotice(t("queuedOffline"));
      setBusy(false);
      return;
    }
    const [r1, r2] = await Promise.all([
      updateScheduleBlock(a.id, { order_index: nextOrderA }),
      updateScheduleBlock(b.id, { order_index: nextOrderB }),
    ]);
    setBusy(false);
    if (!r1.ok || !r2.ok) {
      setError(t("actionFailed"));
      return;
    }
    await load();
  };

  const handleMarkBlockDone = async (block: ScheduleBlock) => {
    const nowIso = new Date().toISOString();
    setBusy(true);
    setError(null);
    if (!isOnline) {
      await enqueueScheduleBlockUpdate({
        blockId: block.id,
        baseVersion: block.version,
        payload: { state: "COMPLETED", actual_ended_at: nowIso },
        localRecord: toLocalBlock(block),
        summary: `Complete ${block.title}`,
      });
      await refreshLocalState();
      await loadOffline();
      setNotice(t("queuedOffline"));
      setBusy(false);
      return;
    }
    const res = await updateScheduleBlock(block.id, {
      state: "COMPLETED",
      actual_ended_at: nowIso,
    });
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    setNotice(t("actionDone"));
    await load();
  };

  const handleDeleteBlock = async (blockId: string) => {
    setBusy(true);
    setError(null);
    const res = await deleteScheduleBlock(blockId);
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    await load();
  };

  if (loading) {
    return <div className="h-56 animate-pulse rounded-2xl bg-muted" />;
  }

  return (
    <div className="space-y-5">
      {error && (
        <p role="alert" className="rounded-lg bg-destructive/10 px-3 py-2 text-base font-semibold text-destructive">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="rounded-lg bg-emerald-100 px-3 py-2 text-base font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200">
          {notice}
        </p>
      )}

      {/* Per-activity Mark Live switches (T040) */}
      <section className="space-y-3 rounded-2xl border border-border bg-card p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-heading text-lg font-bold">
            <Radio className="h-5 w-5 text-emerald-600" aria-hidden="true" />
            {t("activitiesHeading")}
          </h2>
          <div className="flex flex-wrap gap-2">
            <Link
              href={`/events/${slug}/schedule`}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary"
            >
              <ExternalLink className="h-4 w-4" aria-hidden="true" />
              {t("openPublic")}
            </Link>
            <Link
              href={`/events/${slug}/tv`}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary"
            >
              <Monitor className="h-4 w-4" aria-hidden="true" />
              {t("openTv")}
            </Link>
          </div>
        </div>
        {modules.length > 0 && (
          <div className="grid gap-2.5 sm:grid-cols-2">
            {(modules as ModuleWithLive[]).map((mod) => {
              const ls: ActivityLiveStatus = mod.live_status ?? "UPCOMING";
              return (
                <div
                  key={mod.id}
                  className={cn(
                    "flex flex-wrap items-center justify-between gap-2 rounded-xl border p-3",
                    ls === "LIVE"
                      ? "border-emerald-400 bg-emerald-50/70 dark:border-emerald-800 dark:bg-emerald-950/30"
                      : "border-border bg-background",
                  )}
                >
                  <div className="min-w-0 space-y-1">
                    <p className="text-base font-bold">{pickField(locale, mod, "name")}</p>
                    <span
                      className={cn(
                        "inline-flex items-center rounded-full px-2.5 py-0.5 text-sm font-bold",
                        ls === "LIVE"
                          ? "bg-emerald-600 text-white"
                          : ls === "COMPLETED"
                            ? "bg-stone-200 text-stone-800 dark:bg-stone-800 dark:text-stone-200"
                            : "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200",
                      )}
                    >
                      {tLive(`status.${ls}`)}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {ls !== "LIVE" && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleSetModuleLive(mod, "LIVE")}
                        className="inline-flex min-h-12 items-center gap-1.5 rounded-lg bg-emerald-600 px-3 text-sm font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
                      >
                        <Radio className="h-4 w-4" aria-hidden="true" />
                        {ls === "COMPLETED" ? tLive("reopenLive") : tLive("markLive")}
                      </button>
                    )}
                    {ls === "LIVE" && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleSetModuleLive(mod, "COMPLETED")}
                        className="inline-flex min-h-12 items-center gap-1.5 rounded-lg bg-stone-700 px-3 text-sm font-bold text-white hover:bg-stone-800 disabled:opacity-60"
                      >
                        <Check className="h-4 w-4" aria-hidden="true" />
                        {tLive("endLive")}
                      </button>
                    )}
                    {ls !== "UPCOMING" && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleSetModuleLive(mod, "UPCOMING")}
                        className="inline-flex min-h-12 items-center rounded-lg border border-border bg-card px-3 text-sm font-semibold hover:border-primary disabled:opacity-60"
                      >
                        {tLive("resetUpcoming")}
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Active Break banner */}
      {activeBreak && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-amber-400 bg-amber-50 p-4 text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100">
          <div className="flex items-start gap-3">
            <Coffee className="mt-0.5 h-6 w-6 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-heading text-lg font-bold">
                {t("lunchBannerTitle", { title: pickField(locale, activeBreak, "title") })}
              </p>
              <p className="text-base">
                {t("lunchBannerPlanned", { minutes: activeBreak.planned_duration_minutes })}
              </p>
            </div>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleAction("resume_break", { break_id: activeBreak.id })}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-emerald-600 px-5 text-base font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
          >
            <Play className="h-5 w-5" aria-hidden="true" />
            {t("resumeBreak")}
          </button>
        </div>
      )}

      {/* Day selector + live control bar */}
      <section className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-2">
            {availableDays.map((d) => (
              <button
                key={d}
                type="button"
                onClick={() => setSelectedDay(d)}
                className={cn(
                  "min-h-12 rounded-full px-4 text-base font-bold",
                  selectedDay === d
                    ? "bg-primary text-primary-foreground"
                    : "border border-border bg-background hover:border-primary",
                )}
              >
                {t("dayLabel", { day: d })}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy || !isOnline}
              onClick={() => void handleBootstrap()}
              className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              {busy ? t("bootstrapping") : t("bootstrapBtn")}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => setAddingTrackOpen((v) => !v)}
              className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
            >
              {t("addTrackBtn")}
            </button>
          </div>
        </div>

        {/* Live event control buttons */}
        {dayTracks.length > 0 && (
          <div className="flex flex-wrap gap-2 border-t border-border pt-3">
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleAction("start_event")}
              className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-emerald-600 px-5 text-base font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
            >
              <Play className="h-5 w-5" aria-hidden="true" />
              {t("startEvent")}
            </button>
            {!activeBreak && firstPlannedBreak && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void handleAction("start_break", { break_id: firstPlannedBreak.id })
                }
                className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-amber-600 px-5 text-base font-bold text-white hover:bg-amber-700 disabled:opacity-60"
              >
                <Coffee className="h-5 w-5" aria-hidden="true" />
                {t("startBreak")}
              </button>
            )}
            {activeBreak && (
              <button
                type="button"
                disabled={busy}
                onClick={() => void handleAction("resume_break", { break_id: activeBreak.id })}
                className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-emerald-600 px-5 text-base font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
              >
                <Play className="h-5 w-5" aria-hidden="true" />
                {t("resumeBreak")}
              </button>
            )}
          </div>
        )}

        {/* Add Extra Court / Station form */}
        {addingTrackOpen && (
          <div className="space-y-3 rounded-xl border border-primary/30 bg-primary/5 p-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <label className="block space-y-1">
                <span className="text-sm font-semibold">{t("trackTitleLabel")}</span>
                <input
                  type="text"
                  value={newTrackTitle}
                  placeholder={t("trackTitlePlaceholder")}
                  onChange={(e) => setNewTrackTitle(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-sm font-semibold">{t("trackActivityLabel")}</span>
                <select
                  value={newTrackModId}
                  onChange={(e) => setNewTrackModId(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                >
                  <option value="">{t("noLinkedActivity")}</option>
                  {modules.map((m) => (
                    <option key={m.id} value={m.id}>
                      {pickField(locale, m, "name")}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block space-y-1">
                <span className="text-sm font-semibold">{t("defaultMinutesLabel")}</span>
                <input
                  type="number"
                  min={1}
                  max={360}
                  value={newTrackMinutes}
                  onChange={(e) => setNewTrackMinutes(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busy || !newTrackTitle.trim()}
                onClick={() => void handleCreateTrack()}
                className="min-h-12 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-60"
              >
                {t("saveTrack")}
              </button>
              <button
                type="button"
                onClick={() => setAddingTrackOpen(false)}
                className="min-h-12 rounded-lg border border-border bg-background px-4 text-base font-semibold"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Shared Breaks */}
      <section className="space-y-3 rounded-2xl border border-border bg-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-2 font-heading text-base font-bold">
            <Coffee className="h-5 w-5 text-amber-600" aria-hidden="true" />
            {t("breaksTitle")}
          </h3>
          <button
            type="button"
            disabled={!isOnline}
            onClick={() => setAddingBreakOpen((v) => !v)}
            className="min-h-12 rounded-lg border border-border bg-background px-4 text-sm font-semibold hover:border-primary disabled:opacity-60"
          >
            {t("addBreakBtn")}
          </button>
        </div>

        {addingBreakOpen && (
          <div className="flex flex-wrap items-end gap-3 rounded-xl border border-border bg-muted/20 p-3">
            <label className="min-w-[180px] flex-1 space-y-1">
              <span className="text-sm font-semibold">{t("breakTitleLabel")}</span>
              <input
                type="text"
                placeholder={t("breakTitleDefault")}
                value={newBreakTitle}
                onChange={(e) => setNewBreakTitle(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>
            <label className="w-32 space-y-1">
              <span className="text-sm font-semibold">{t("breakMinutesLabel")}</span>
              <input
                type="number"
                min={5}
                max={240}
                value={newBreakMinutes}
                onChange={(e) => setNewBreakMinutes(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleCreateBreak()}
              className="min-h-12 rounded-lg bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-60"
            >
              {t("saveBreak")}
            </button>
          </div>
        )}

        {dayBreaks.length > 0 && (
          <div className="space-y-2">
            {dayBreaks.map((br) => (
              <div
                key={br.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background p-3"
              >
                <div className="space-y-1">
                  <p className="text-base font-bold">{pickField(locale, br, "title")}</p>
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="rounded-full bg-muted px-2.5 py-0.5 font-semibold">
                      {t(`breakState.${br.state}`)}
                    </span>
                    <span className="text-muted-foreground">
                      {t("minutesShort", { minutes: br.planned_duration_minutes })}
                    </span>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  {br.state === "PLANNED" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleAction("start_break", { break_id: br.id })}
                      className="min-h-12 rounded-lg bg-amber-600 px-3 text-sm font-bold text-white"
                    >
                      {t("startBreak")}
                    </button>
                  )}
                  {br.state === "ACTIVE" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleAction("resume_break", { break_id: br.id })}
                      className="min-h-12 rounded-lg bg-emerald-600 px-3 text-sm font-bold text-white"
                    >
                      {t("resumeBreak")}
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy || !isOnline}
                    onClick={() => void handleDeleteBreak(br.id)}
                    aria-label={t("deleteBreak")}
                    className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive disabled:opacity-50"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Parallel tracks */}
      {dayTracks.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-border bg-card p-6 text-center text-base text-muted-foreground">
          {t("emptyStaff")}
        </p>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {dayTracks.map((track) => {
            const sortedBlocks = [...track.blocks].sort((a, b) => a.order_index - b.order_index);
            return (
              <section
                key={track.id}
                className="flex flex-col space-y-3 rounded-2xl border border-border bg-card p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0 space-y-1">
                    <h3 className="font-heading text-lg font-bold">
                      {pickField(locale, track, "title")}
                    </h3>
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span
                        className={cn(
                          "rounded-full px-2.5 py-0.5 font-semibold",
                          track.state === "RUNNING"
                            ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
                            : track.state === "PAUSED_BREAK"
                              ? "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200"
                              : "bg-muted text-foreground",
                        )}
                      >
                        {t(`trackState.${track.state}`)}
                      </span>
                      {track.active_offset_minutes !== 0 && (
                        <span className="rounded-full bg-sky-100 px-2.5 py-0.5 font-semibold text-sky-900 dark:bg-sky-950/60 dark:text-sky-200">
                          {t("offsetLabel", { minutes: track.active_offset_minutes })}
                        </span>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={busy || !isOnline}
                    onClick={() => setConfirmDeleteTrackId(track.id)}
                    aria-label={t("deleteTrack")}
                    className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive disabled:opacity-50"
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>

                {/* Track confirm delete */}
                {confirmDeleteTrackId === track.id && (
                  <div className="space-y-2 rounded-xl border border-rose-300 bg-rose-50 p-3 dark:bg-rose-950/40">
                    <p className="text-base font-semibold">
                      {t("confirmDeleteTrack", { title: pickField(locale, track, "title") })}
                    </p>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => void handleDeleteTrack(track.id)}
                        className="min-h-12 flex-1 rounded-lg bg-destructive px-3 text-base font-bold text-white"
                      >
                        {t("deleteTrack")}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteTrackId(null)}
                        className="min-h-12 flex-1 rounded-lg border border-border bg-background px-3 text-base font-semibold"
                      >
                        {t("cancel")}
                      </button>
                    </div>
                  </div>
                )}

                {/* Per-track controls */}
                <div className="flex flex-wrap gap-2">
                  {track.state === "NOT_STARTED" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleAction("start_track", { track_id: track.id })}
                      className="inline-flex min-h-12 items-center gap-1.5 rounded-lg bg-emerald-600 px-3 text-sm font-bold text-white"
                    >
                      <Play className="h-4 w-4" aria-hidden="true" />
                      {t("startTrack")}
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void handleAction("shift_track", { track_id: track.id, delta_minutes: -5 })
                    }
                    className="min-h-12 rounded-lg border border-border bg-background px-3 text-sm font-semibold hover:border-primary"
                  >
                    {t("shiftMinus5")}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void handleAction("shift_track", { track_id: track.id, delta_minutes: 5 })
                    }
                    className="min-h-12 rounded-lg border border-border bg-background px-3 text-sm font-semibold hover:border-primary"
                  >
                    {t("shiftPlus5")}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void handleAction("shift_track", { track_id: track.id, delta_minutes: 10 })
                    }
                    className="min-h-12 rounded-lg border border-border bg-background px-3 text-sm font-semibold hover:border-primary"
                  >
                    {t("shiftPlus10")}
                  </button>
                </div>

                {/* Ordered blocks */}
                {sortedBlocks.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-border p-4 text-center text-base text-muted-foreground">
                    {t("emptyBlocks")}
                  </p>
                ) : (
                  <ol className="space-y-2">
                    {sortedBlocks.map((block, idx) => {
                      const startClock = formatScheduleClock(block.projected_start_at, locale);
                      const endClock = formatScheduleClock(block.projected_end_at, locale);
                      const draftVal =
                        durationDrafts[block.id] ?? String(block.duration_minutes);
                      return (
                        <li
                          key={block.id}
                          className={cn(
                            "space-y-2 rounded-xl border p-3",
                            block.state === "COMPLETED"
                              ? "border-border bg-muted/40 opacity-80"
                              : block.state === "IN_PROGRESS"
                                ? "border-emerald-400 bg-emerald-50/50 dark:bg-emerald-950/25"
                                : "border-border bg-background",
                          )}
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div className="min-w-0 flex-1 space-y-1">
                              <p className="text-base font-bold">
                                {pickField(locale, block, "title") || "—"}
                              </p>
                              <div className="flex flex-wrap items-center gap-2 text-sm">
                                <span className="rounded-full bg-muted px-2.5 py-0.5 font-semibold">
                                  {t(`blockState.${block.state}`)}
                                </span>
                                {block.after_break_id && (
                                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                    {t("afterBreakBadge")}
                                  </span>
                                )}
                                <span className="inline-flex items-center gap-1 text-muted-foreground tabular-nums">
                                  <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                                  {startClock
                                    ? `${startClock}${endClock ? ` – ${endClock}` : ""}`
                                    : t("timeTba")}
                                </span>
                              </div>
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center gap-2">
                            <div className="flex items-center gap-1.5">
                              <input
                                type="number"
                                min={1}
                                max={360}
                                aria-label={t("blockMinutesLabel")}
                                value={draftVal}
                                onChange={(e) =>
                                  setDurationDrafts((prev) => ({
                                    ...prev,
                                    [block.id]: e.target.value,
                                  }))
                                }
                                onBlur={() => void handleUpdateBlockDuration(block)}
                                className="min-h-12 w-20 rounded-lg border border-border bg-background px-2 text-center text-base tabular-nums"
                              />
                              <span className="text-sm text-muted-foreground">
                                {t("minutesShort", { minutes: block.duration_minutes }).replace(/^\d+\s*/, "")}
                              </span>
                            </div>
                            <button
                              type="button"
                              disabled={busy || idx === 0}
                              onClick={() => void handleMoveBlock(track, idx, -1)}
                              aria-label={t("moveUp")}
                              className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border bg-card disabled:opacity-40"
                            >
                              <ArrowUp className="h-4 w-4" aria-hidden="true" />
                            </button>
                            <button
                              type="button"
                              disabled={busy || idx === sortedBlocks.length - 1}
                              onClick={() => void handleMoveBlock(track, idx, 1)}
                              aria-label={t("moveDown")}
                              className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border bg-card disabled:opacity-40"
                            >
                              <ArrowDown className="h-4 w-4" aria-hidden="true" />
                            </button>
                            {block.state !== "COMPLETED" && (
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() => void handleMarkBlockDone(block)}
                                className="inline-flex min-h-12 items-center gap-1 rounded-lg bg-emerald-600 px-3 text-sm font-bold text-white"
                              >
                                <Check className="h-4 w-4" aria-hidden="true" />
                                {t("markDone")}
                              </button>
                            )}
                            <button
                              type="button"
                              disabled={busy || !isOnline}
                              onClick={() => void handleDeleteBlock(block.id)}
                              aria-label={t("deleteBlock")}
                              className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive disabled:opacity-40"
                            >
                              <Trash2 className="h-4 w-4" aria-hidden="true" />
                            </button>
                          </div>
                        </li>
                      );
                    })}
                  </ol>
                )}

                {/* Add item inside track */}
                {addingBlockTrackId === track.id ? (
                  <div className="space-y-2 rounded-xl border border-primary/30 bg-primary/5 p-3">
                    <div className="flex flex-wrap gap-2">
                      <input
                        type="text"
                        placeholder={t("blockTitleLabel")}
                        value={newBlockTitle}
                        onChange={(e) => setNewBlockTitle(e.target.value)}
                        className="min-h-12 min-w-[160px] flex-1 rounded-lg border border-border bg-background px-3 text-base"
                      />
                      <input
                        type="number"
                        min={1}
                        max={360}
                        aria-label={t("blockMinutesLabel")}
                        value={newBlockMinutes}
                        onChange={(e) => setNewBlockMinutes(e.target.value)}
                        className="min-h-12 w-24 rounded-lg border border-border bg-background px-3 text-base"
                      />
                    </div>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busy || !newBlockTitle.trim()}
                        onClick={() => void handleCreateBlock(track)}
                        className="min-h-12 flex-1 rounded-lg bg-primary px-3 text-base font-bold text-primary-foreground disabled:opacity-60"
                      >
                        {t("saveBlock")}
                      </button>
                      <button
                        type="button"
                        onClick={() => setAddingBlockTrackId(null)}
                        className="min-h-12 rounded-lg border border-border bg-background px-3 text-base font-semibold"
                      >
                        {t("cancel")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <button
                    type="button"
                    disabled={!isOnline}
                    onClick={() => {
                      setAddingBlockTrackId(track.id);
                      setNewBlockTitle("");
                      setNewBlockMinutes(String(track.default_item_minutes));
                    }}
                    className="mt-auto min-h-12 w-full rounded-lg border border-dashed border-border text-sm font-semibold hover:border-primary disabled:opacity-50"
                  >
                    {t("addBlockBtn")}
                  </button>
                )}
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
