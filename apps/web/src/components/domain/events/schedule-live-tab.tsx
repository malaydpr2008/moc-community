"use client";

import type { ActivityModule } from "@moc-community/api-client";
import {
  ArrowDown,
  ArrowUp,
  CalendarClock,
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
import {
  formatScheduleClock,
  projectScheduleClient,
  type ProjectedScheduleBlock,
  type ProjectedScheduleTrack,
  type ScheduleBreakInput,
} from "@/lib/events/schedule";
import {
  localDb,
  type LocalModuleRecord,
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
import { LoadingBox } from "@/components/ui/loading-box";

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

function toScheduleBreakFromProjected(
  br: ScheduleBreakInput,
  fallback: LocalScheduleBreakRecord | undefined,
  festivalId: string,
): ScheduleBreak {
  return {
    id: br.id,
    festival_id: fallback?.festival_id ?? festivalId,
    day_number: br.day_number,
    title: br.title,
    title_hi: br.title_hi ?? fallback?.title_hi ?? "",
    planned_duration_minutes: br.planned_duration_minutes,
    state: br.state,
    actual_started_at: br.actual_started_at ?? null,
    actual_resumed_at: br.actual_resumed_at ?? null,
    display_order: br.display_order ?? fallback?.display_order ?? 0,
    version: fallback?.version ?? 0,
  };
}

function toScheduleBlockFromProjected(
  b: ProjectedScheduleBlock,
  fallback: LocalScheduleBlockRecord | undefined,
  trackId: string,
): ScheduleBlock {
  return {
    id: b.id,
    track_id: b.track_id ?? fallback?.track_id ?? trackId,
    category_id: b.category_id ?? fallback?.category_id ?? null,
    match_id: b.match_id ?? fallback?.match_id ?? null,
    performance_id: b.performance_id ?? fallback?.performance_id ?? null,
    order_index: b.order_index,
    title: b.title ?? fallback?.title ?? "",
    title_hi: b.title_hi ?? fallback?.title_hi ?? "",
    duration_minutes: b.duration_minutes,
    state: b.state,
    actual_started_at: b.actual_started_at ?? null,
    actual_ended_at: b.actual_ended_at ?? null,
    projected_start_at: b.projected_start_at,
    projected_end_at: b.projected_end_at,
    after_break_id: b.after_break_id ?? fallback?.after_break_id ?? null,
    version: fallback?.version ?? 0,
  };
}

function toScheduleTrackFromProjected(
  tr: ProjectedScheduleTrack,
  fallback: LocalScheduleTrackRecord | undefined,
  blockById: Map<string, LocalScheduleBlockRecord>,
  festivalId: string,
  moduleLiveById: Map<string, ActivityLiveStatus>,
): ScheduleTrack {
  const modId = tr.activity_module_id ?? fallback?.activity_module_id ?? null;
  return {
    id: tr.id,
    festival_id: tr.festival_id ?? fallback?.festival_id ?? festivalId,
    activity_module_id: modId,
    activity_live_status: modId ? (moduleLiveById.get(modId) ?? null) : null,
    title: tr.title,
    title_hi: tr.title_hi ?? fallback?.title_hi ?? "",
    day_number: tr.day_number,
    default_item_minutes: tr.default_item_minutes,
    state: tr.state,
    planned_start_time: tr.planned_start_time ?? null,
    anchor_started_at: tr.anchor_started_at ?? null,
    active_offset_minutes: tr.active_offset_minutes ?? fallback?.active_offset_minutes ?? 0,
    display_order: tr.display_order ?? fallback?.display_order ?? 0,
    version: fallback?.version ?? 0,
    blocks: tr.blocks.map((b) =>
      toScheduleBlockFromProjected(b, blockById.get(b.id), tr.id),
    ),
  };
}

function mergeScheduleForDays(
  prev: FestivalScheduleResponse | null,
  incoming: FestivalScheduleResponse,
  scopedDays: readonly number[],
): FestivalScheduleResponse {
  if (!prev || prev.festival.id !== incoming.festival.id) {
    return incoming;
  }
  const daySet = new Set<number>(scopedDays);
  for (const tr of incoming.tracks) daySet.add(tr.day_number);
  for (const br of incoming.breaks) daySet.add(br.day_number);

  const tracks = [
    ...prev.tracks.filter((tr) => !daySet.has(tr.day_number)),
    ...incoming.tracks,
  ];
  const breaks = [
    ...prev.breaks.filter((br) => !daySet.has(br.day_number)),
    ...incoming.breaks,
  ];
  const active_break =
    incoming.active_break ?? breaks.find((br) => br.state === "ACTIVE") ?? null;
  return {
    ...incoming,
    tracks,
    breaks,
    active_break,
  };
}

function toLocalModule(mod: ModuleWithLive): LocalModuleRecord {
  return {
    id: mod.id,
    festival_id: mod.festival_id,
    name: mod.name ?? "",
    name_hi: mod.name_hi,
    slug: mod.slug ?? "",
    kind: mod.kind ?? "",
    entry_kind: mod.entry_kind,
    template_type: mod.template_type ?? "",
    template_config:
      mod.template_config && typeof mod.template_config === "object"
        ? (mod.template_config as Record<string, unknown>)
        : {},
    rules_summary: mod.rules_summary,
    rules_summary_hi: mod.rules_summary_hi,
    display_order: mod.display_order,
    live_status: mod.live_status ?? "UPCOMING",
    live_started_at: mod.live_started_at ?? null,
    live_ended_at: mod.live_ended_at ?? null,
    categories_count: mod.categories_count,
    registrations_count: mod.registrations_count,
    version: mod.version ?? 0,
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
  festivalStartDate = null,
  modules,
  onFestivalChanged,
}: {
  festivalId: string;
  slug: string;
  festivalStartDate?: string | null;
  modules: ActivityModule[];
  onFestivalChanged: () => void | Promise<void>;
}) {
  const t = useTranslations("schedule");
  const tLive = useTranslations("live");
  const tPlan = useTranslations("dayPlan");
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
  const [confirmDeleteBreakId, setConfirmDeleteBreakId] = useState<string | null>(null);
  const [confirmDeleteBlockId, setConfirmDeleteBlockId] = useState<string | null>(null);
  const [localModules, setLocalModules] = useState<LocalModuleRecord[]>([]);

  const [addingBreakOpen, setAddingBreakOpen] = useState(false);
  const [newBreakTitle, setNewBreakTitle] = useState("");
  const [newBreakMinutes, setNewBreakMinutes] = useState("60");

  const [addingBlockTrackId, setAddingBlockTrackId] = useState<string | null>(null);
  const [newBlockTitle, setNewBlockTitle] = useState("");
  const [newBlockMinutes, setNewBlockMinutes] = useState("15");
  const [durationDrafts, setDurationDrafts] = useState<Record<string, string>>({});

  const loadOffline = useCallback(async () => {
    const [tracks, breaks, mods] = await Promise.all([
      localDb.schedule_tracks.where("festival_id").equals(festivalId).toArray().catch(() => []),
      localDb.schedule_breaks.where("festival_id").equals(festivalId).toArray().catch(() => []),
      localDb.modules.where("festival_id").equals(festivalId).toArray().catch(() => []),
    ]);
    setLocalModules(mods);
    const trackIds = tracks.map((tr) => tr.id);
    const blocks = trackIds.length
      ? await localDb.schedule_blocks.where("track_id").anyOf(trackIds).toArray().catch(() => [])
      : [];
    const trackById = new Map(tracks.map((tr) => [tr.id, tr]));
    const blockById = new Map(blocks.map((b) => [b.id, b]));
    const breakById = new Map(breaks.map((br) => [br.id, br]));
    const moduleLiveById = new Map<string, ActivityLiveStatus>();
    for (const mod of mods) {
      if (mod.live_status) moduleLiveById.set(mod.id, mod.live_status);
    }
    const blocksByTrack = new Map<string, LocalScheduleBlockRecord[]>();
    for (const b of blocks) {
      const list = blocksByTrack.get(b.track_id) ?? [];
      list.push(b);
      blocksByTrack.set(b.track_id, list);
    }
    const nowIso = new Date().toISOString();
    const projected = projectScheduleClient(
      tracks.map((tr) => ({
        ...tr,
        blocks: (blocksByTrack.get(tr.id) ?? []).sort((a, b) => a.order_index - b.order_index),
      })),
      breaks,
      nowIso,
      { festivalStartDate },
    );
    setSchedule({
      festival: { id: festivalId, slug, title: "", title_hi: "", status: "LIVE" },
      server_now: nowIso,
      active_break: projected.active_break
        ? toScheduleBreakFromProjected(
            projected.active_break,
            breakById.get(projected.active_break.id),
            festivalId,
          )
        : null,
      breaks: projected.breaks.map((br) =>
        toScheduleBreakFromProjected(br, breakById.get(br.id), festivalId),
      ),
      tracks: projected.tracks.map((tr) =>
        toScheduleTrackFromProjected(
          tr,
          trackById.get(tr.id),
          blockById,
          festivalId,
          moduleLiveById,
        ),
      ),
    });
  }, [festivalId, slug, festivalStartDate]);

  const persistSchedule = useCallback(async (data: FestivalScheduleResponse, scopedDays?: readonly number[]) => {
    try {
      const [pendingOutbox, existingTracks, existingBreaks] = await Promise.all([
        localDb.sync_outbox.where("status").anyOf("QUEUED", "RETRYING").toArray(),
        localDb.schedule_tracks.where("festival_id").equals(festivalId).toArray(),
        localDb.schedule_breaks.where("festival_id").equals(festivalId).toArray(),
      ]);
      const pendingTrackIds = new Set<string>();
      const pendingBlockIds = new Set<string>();
      const pendingBreakIds = new Set<string>();
      for (const item of pendingOutbox) {
        if (item.entity_type === "ScheduleTrack") pendingTrackIds.add(item.entity_id);
        else if (item.entity_type === "ScheduleBlock") pendingBlockIds.add(item.entity_id);
        else if (item.entity_type === "ScheduleBreak") pendingBreakIds.add(item.entity_id);
      }

      const scopedDaySet = scopedDays?.length ? new Set<number>(scopedDays) : null;
      if (scopedDaySet) {
        for (const tr of data.tracks) scopedDaySet.add(tr.day_number);
        for (const br of data.breaks) scopedDaySet.add(br.day_number);
      }
      const inScope = (day: number) => !scopedDaySet || scopedDaySet.has(day);

      const keepTrackIds = new Set(data.tracks.map((tr) => tr.id));
      const keepBreakIds = new Set(data.breaks.map((br) => br.id));
      const incomingBlocks = data.tracks.flatMap((tr) => tr.blocks.map(toLocalBlock));
      const keepBlockIds = new Set(incomingBlocks.map((b) => b.id));

      const scopedTrackIds = Array.from(
        new Set([
          ...existingTracks.filter((tr) => inScope(tr.day_number)).map((tr) => tr.id),
          ...data.tracks.map((tr) => tr.id),
        ]),
      );
      const existingBlocks = scopedTrackIds.length
        ? await localDb.schedule_blocks.where("track_id").anyOf(scopedTrackIds).toArray()
        : [];

      const tracksToPut = data.tracks
        .filter((tr) => !pendingTrackIds.has(tr.id))
        .map(toLocalTrack);
      const breaksToPut = data.breaks
        .filter((br) => !pendingBreakIds.has(br.id))
        .map(toLocalBreak);
      const blocksToPut = incomingBlocks.filter((b) => !pendingBlockIds.has(b.id));

      const tracksToDelete = existingTracks
        .filter((tr) => inScope(tr.day_number) && !keepTrackIds.has(tr.id) && !pendingTrackIds.has(tr.id))
        .map((tr) => tr.id);
      const breaksToDelete = existingBreaks
        .filter((br) => inScope(br.day_number) && !keepBreakIds.has(br.id) && !pendingBreakIds.has(br.id))
        .map((br) => br.id);
      const blocksToDelete = existingBlocks
        .filter((b) => !keepBlockIds.has(b.id) && !pendingBlockIds.has(b.id))
        .map((b) => b.id);

      await localDb.transaction(
        "rw",
        [localDb.schedule_tracks, localDb.schedule_blocks, localDb.schedule_breaks],
        async () => {
          if (tracksToDelete.length) await localDb.schedule_tracks.bulkDelete(tracksToDelete);
          if (breaksToDelete.length) await localDb.schedule_breaks.bulkDelete(breaksToDelete);
          if (blocksToDelete.length) await localDb.schedule_blocks.bulkDelete(blocksToDelete);
          if (tracksToPut.length) await localDb.schedule_tracks.bulkPut(tracksToPut);
          if (breaksToPut.length) await localDb.schedule_breaks.bulkPut(breaksToPut);
          if (blocksToPut.length) await localDb.schedule_blocks.bulkPut(blocksToPut);
        },
      );
    } catch {
      // Ignore cache write errors
    }
  }, [festivalId]);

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

  useEffect(() => {
    void localDb.modules
      .where("festival_id")
      .equals(festivalId)
      .toArray()
      .then((mods) => {
        if (mods.length) setLocalModules(mods);
      })
      .catch(() => {});
  }, [festivalId, modules]);

  const displayModules = useMemo<ModuleWithLive[]>(() => {
    const localById = new Map(localModules.map((m) => [m.id, m]));
    return (modules as ModuleWithLive[]).map((mod) => {
      const local = localById.get(mod.id);
      if (!local) return mod;
      return {
        ...mod,
        live_status: !isOnline ? (local.live_status ?? mod.live_status) : (mod.live_status ?? local.live_status),
        version: local.version ?? mod.version,
      };
    });
  }, [modules, localModules, isOnline]);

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
      try {
        const existingMod = await localDb.modules.get(mod.id).catch(() => undefined);
        if (!existingMod) {
          await localDb.modules.put(toLocalModule(mod));
        }
        await enqueueModuleLiveStatus({
          moduleId: mod.id,
          baseVersion: existingMod?.version ?? mod.version ?? 0,
          liveStatus: nextStatus,
          summary: `${pickField(locale, mod, "name")}: ${nextStatus}`,
        });
        await refreshLocalState();
        const updatedMods = await localDb.modules
          .where("festival_id")
          .equals(festivalId)
          .toArray()
          .catch(() => []);
        setLocalModules(updatedMods);
        await loadOffline();
        setNotice(tLive("liveStatusQueued"));
        await onFestivalChanged();
      } catch {
        setError(tLive("liveStatusFailed"));
      } finally {
        setBusy(false);
      }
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
    const scopedDays = [selectedDay];
    const nextData = res.data;
    setSchedule((prev) => mergeScheduleForDays(prev, nextData, scopedDays));
    void persistSchedule(nextData, scopedDays);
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
        let queuedAny = false;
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
              queuedAny = true;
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
            queuedAny = true;
          }
        } else if (action === "shift_track" && opts?.track_id && opts.delta_minutes) {
          const tr = dayTracks.find((x) => x.id === opts.track_id);
          if (tr) {
            const nextOffset = Math.max(-360, Math.min(360, tr.active_offset_minutes + opts.delta_minutes));
            await enqueueScheduleTrackUpdate({
              trackId: tr.id,
              baseVersion: tr.version,
              payload: { active_offset_minutes: nextOffset },
              localRecord: toLocalTrack(tr),
              summary: `Shift ${tr.title} ${opts.delta_minutes}m`,
            });
            queuedAny = true;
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
            queuedAny = true;
            for (const tr of dayTracks) {
              if (tr.state === "RUNNING") {
                await enqueueScheduleTrackUpdate({
                  trackId: tr.id,
                  baseVersion: tr.version,
                  payload: { state: "PAUSED_BREAK" },
                  localRecord: toLocalTrack(tr),
                  summary: `Pause ${tr.title}`,
                });
              }
            }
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
            queuedAny = true;
            for (const tr of dayTracks) {
              if (tr.state === "PAUSED_BREAK") {
                await enqueueScheduleTrackUpdate({
                  trackId: tr.id,
                  baseVersion: tr.version,
                  payload: { state: "RUNNING" },
                  localRecord: toLocalTrack(tr),
                  summary: `Resume ${tr.title}`,
                });
              }
            }
          }
        }
        await refreshLocalState();
        await loadOffline();
        if (queuedAny) setNotice(t("queuedOffline"));
      } catch {
        setNotice(null);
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
    const scopedDays = [selectedDay];
    const nextData = res.data;
    setSchedule((prev) => mergeScheduleForDays(prev, nextData, scopedDays));
    void persistSchedule(nextData, scopedDays);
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
    setConfirmDeleteBreakId(null);
    setBusy(true);
    setError(null);
    setNotice(null);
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
    setNotice(null);
    if (!isOnline) {
      try {
        await enqueueScheduleBlockUpdate({
          blockId: block.id,
          baseVersion: block.version,
          payload: { duration_minutes: mins },
          localRecord: toLocalBlock(block),
          summary: `${block.title}: ${mins}m`,
        });
        await refreshLocalState();
        await loadOffline();
        setDurationDrafts((prev) => {
          const next = { ...prev };
          delete next[block.id];
          return next;
        });
        setNotice(t("queuedOffline"));
      } catch {
        setNotice(null);
        setError(t("actionFailed"));
      } finally {
        setBusy(false);
      }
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
    const hasTies =
      new Set(sorted.map((item) => item.order_index)).size !== sorted.length;
    const updates: Array<{ block: ScheduleBlock; orderIndex: number }> = [];
    if (hasTies) {
      const reordered = [...sorted];
      const [moved] = reordered.splice(index, 1);
      reordered.splice(targetIdx, 0, moved);
      reordered.forEach((blk, idx) => {
        if (blk.order_index !== idx) {
          updates.push({ block: blk, orderIndex: idx });
        }
      });
    } else {
      const a = sorted[index];
      const b = sorted[targetIdx];
      updates.push({ block: a, orderIndex: b.order_index });
      updates.push({ block: b, orderIndex: a.order_index });
    }
    if (updates.length === 0) return;

    setBusy(true);
    setError(null);
    setNotice(null);
    if (!isOnline) {
      try {
        for (const u of updates) {
          await enqueueScheduleBlockUpdate({
            blockId: u.block.id,
            baseVersion: u.block.version,
            payload: { order_index: u.orderIndex },
            localRecord: toLocalBlock(u.block),
            summary: `Reorder ${u.block.title}`,
          });
        }
        await refreshLocalState();
        await loadOffline();
        setNotice(t("queuedOffline"));
      } catch {
        setNotice(null);
        setError(t("actionFailed"));
      } finally {
        setBusy(false);
      }
      return;
    }
    const results = await Promise.all(
      updates.map((u) => updateScheduleBlock(u.block.id, { order_index: u.orderIndex })),
    );
    setBusy(false);
    if (results.some((r) => !r.ok)) {
      setError(t("actionFailed"));
      return;
    }
    await load();
  };

  const handleMarkBlockDone = async (block: ScheduleBlock) => {
    const nowIso = new Date().toISOString();
    setBusy(true);
    setError(null);
    setNotice(null);
    if (!isOnline) {
      try {
        await enqueueScheduleBlockUpdate({
          blockId: block.id,
          baseVersion: block.version,
          payload: { state: "COMPLETED", actual_ended_at: nowIso },
          localRecord: toLocalBlock(block),
          summary: `Complete ${block.title}`,
        });
        const parentTrack = schedule?.tracks.find((tr) => tr.id === block.track_id);
        if (parentTrack && parentTrack.active_offset_minutes !== 0) {
          await enqueueScheduleTrackUpdate({
            trackId: parentTrack.id,
            baseVersion: parentTrack.version,
            payload: { active_offset_minutes: 0 },
            localRecord: toLocalTrack(parentTrack),
            summary: `Reset offset ${parentTrack.title}`,
          });
        }
        await refreshLocalState();
        await loadOffline();
        setNotice(t("queuedOffline"));
      } catch {
        setNotice(null);
        setError(t("actionFailed"));
      } finally {
        setBusy(false);
      }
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
    setConfirmDeleteBlockId(null);
    setBusy(true);
    setError(null);
    setNotice(null);
    const res = await deleteScheduleBlock(blockId);
    setBusy(false);
    if (!res.ok) {
      setError(t("actionFailed"));
      return;
    }
    setNotice(t("actionDone"));
    await load();
  };

  if (loading) {
    return <LoadingBox className="h-56 rounded-2xl bg-muted" />;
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

      <Link
        href={`/work/events/${slug}/plan`}
        className="flex min-h-14 items-center gap-3 rounded-xl bg-foreground px-4 py-3 text-background hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <CalendarClock className="h-6 w-6 shrink-0" aria-hidden="true" />
        <span className="min-w-0">
          <strong className="block text-lg leading-6">{tPlan("title")}</strong>
          <span className="block leading-6">{tPlan("linkHint")}</span>
        </span>
      </Link>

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
              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
            >
              <ExternalLink className="h-4 w-4" aria-hidden="true" />
              {t("openPublic")}
            </Link>
            <Link
              href={`/events/${slug}/tv`}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary"
            >
              <Monitor className="h-4 w-4" aria-hidden="true" />
              {t("openTv")}
            </Link>
          </div>
        </div>
        {displayModules.length > 0 && (
          <div className="grid gap-2.5 sm:grid-cols-2">
            {displayModules.map((mod) => {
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
                        className="inline-flex min-h-12 items-center gap-1.5 rounded-lg bg-emerald-600 px-3 text-base font-bold text-white hover:bg-emerald-700 disabled:opacity-60"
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
                        className="inline-flex min-h-12 items-center gap-1.5 rounded-lg bg-stone-700 px-3 text-base font-bold text-white hover:bg-stone-800 disabled:opacity-60"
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
                        className="inline-flex min-h-12 items-center rounded-lg border border-border bg-card px-3 text-base font-semibold hover:border-primary disabled:opacity-60"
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
                <span className="text-base font-semibold">{t("trackTitleLabel")}</span>
                <input
                  type="text"
                  value={newTrackTitle}
                  placeholder={t("trackTitlePlaceholder")}
                  onChange={(e) => setNewTrackTitle(e.target.value)}
                  className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
                />
              </label>
              <label className="block space-y-1">
                <span className="text-base font-semibold">{t("trackActivityLabel")}</span>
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
                <span className="text-base font-semibold">{t("defaultMinutesLabel")}</span>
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
            className="min-h-12 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
          >
            {t("addBreakBtn")}
          </button>
        </div>

        {addingBreakOpen && (
          <div className="flex flex-wrap items-end gap-3 rounded-xl border border-border bg-muted/20 p-3">
            <label className="min-w-[180px] flex-1 space-y-1">
              <span className="text-base font-semibold">{t("breakTitleLabel")}</span>
              <input
                type="text"
                placeholder={t("breakTitleDefault")}
                value={newBreakTitle}
                onChange={(e) => setNewBreakTitle(e.target.value)}
                className="min-h-12 w-full rounded-lg border border-border bg-background px-3 text-base"
              />
            </label>
            <label className="w-32 space-y-1">
              <span className="text-base font-semibold">{t("breakMinutesLabel")}</span>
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
                className="space-y-2 rounded-xl border border-border bg-background p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="space-y-1">
                    <p className="text-base font-bold">{pickField(locale, br, "title")}</p>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-full bg-muted px-2.5 py-0.5 text-sm font-semibold">
                        {t(`breakState.${br.state}`)}
                      </span>
                      <span className="text-base text-muted-foreground">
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
                        className="min-h-12 rounded-lg bg-amber-600 px-3 text-base font-bold text-white"
                      >
                        {t("startBreak")}
                      </button>
                    )}
                    {br.state === "ACTIVE" && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleAction("resume_break", { break_id: br.id })}
                        className="min-h-12 rounded-lg bg-emerald-600 px-3 text-base font-bold text-white"
                      >
                        {t("resumeBreak")}
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={busy || !isOnline}
                      onClick={() => setConfirmDeleteBreakId(br.id)}
                      aria-label={t("deleteBreak")}
                      className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive disabled:opacity-50"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>
                </div>
                {confirmDeleteBreakId === br.id && (
                  <div
                    role="alert"
                    className="space-y-2 rounded-xl border border-rose-300 bg-rose-50 p-3 dark:bg-rose-950/40"
                  >
                    <p className="text-base font-semibold">
                      {t("confirmDeleteBreak", { title: pickField(locale, br, "title") })}
                    </p>
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => void handleDeleteBreak(br.id)}
                        className="min-h-12 flex-1 rounded-lg bg-destructive px-3 text-base font-bold text-white"
                      >
                        {t("deleteBreak")}
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteBreakId(null)}
                        className="min-h-12 flex-1 rounded-lg border border-border bg-background px-3 text-base font-semibold"
                      >
                        {t("cancel")}
                      </button>
                    </div>
                  </div>
                )}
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
                          {t("offsetLabel", {
                            minutes:
                              track.active_offset_minutes > 0
                                ? `+${track.active_offset_minutes}`
                                : String(track.active_offset_minutes),
                          })}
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
                      className="inline-flex min-h-12 items-center gap-1.5 rounded-lg bg-emerald-600 px-3 text-base font-bold text-white"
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
                    className="min-h-12 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:border-primary"
                  >
                    {t("shiftMinus5")}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void handleAction("shift_track", { track_id: track.id, delta_minutes: 5 })
                    }
                    className="min-h-12 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:border-primary"
                  >
                    {t("shiftPlus5")}
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      void handleAction("shift_track", { track_id: track.id, delta_minutes: 10 })
                    }
                    className="min-h-12 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:border-primary"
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
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="rounded-full bg-muted px-2.5 py-0.5 text-sm font-semibold">
                                  {t(`blockState.${block.state}`)}
                                </span>
                                {block.after_break_id && (
                                  <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                    {t("afterBreakBadge")}
                                  </span>
                                )}
                                <span className="inline-flex items-center gap-1 text-base text-muted-foreground tabular-nums">
                                  <Clock className="h-4 w-4" aria-hidden="true" />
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
                              <span className="text-base text-muted-foreground">
                                {t("minutesUnit")}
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
                                className="inline-flex min-h-12 items-center gap-1 rounded-lg bg-emerald-600 px-3 text-base font-bold text-white"
                              >
                                <Check className="h-4 w-4" aria-hidden="true" />
                                {t("markDone")}
                              </button>
                            )}
                            <button
                              type="button"
                              disabled={busy || !isOnline}
                              onClick={() => setConfirmDeleteBlockId(block.id)}
                              aria-label={t("deleteBlock")}
                              className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-lg border border-border text-muted-foreground hover:border-destructive hover:text-destructive disabled:opacity-40"
                            >
                              <Trash2 className="h-4 w-4" aria-hidden="true" />
                            </button>
                          </div>
                          {confirmDeleteBlockId === block.id && (
                            <div
                              role="alert"
                              className="space-y-2 rounded-xl border border-rose-300 bg-rose-50 p-3 dark:bg-rose-950/40"
                            >
                              <p className="text-base font-semibold">
                                {t("confirmDeleteBlock", {
                                  title: pickField(locale, block, "title") || "—",
                                })}
                              </p>
                              <div className="flex gap-2">
                                <button
                                  type="button"
                                  onClick={() => void handleDeleteBlock(block.id)}
                                  className="min-h-12 flex-1 rounded-lg bg-destructive px-3 text-base font-bold text-white"
                                >
                                  {t("deleteBlock")}
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setConfirmDeleteBlockId(null)}
                                  className="min-h-12 flex-1 rounded-lg border border-border bg-background px-3 text-base font-semibold"
                                >
                                  {t("cancel")}
                                </button>
                              </div>
                            </div>
                          )}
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
                        aria-label={t("blockTitleLabel")}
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
                    className="mt-auto min-h-12 w-full rounded-lg border border-dashed border-border text-base font-semibold hover:border-primary disabled:opacity-50"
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
