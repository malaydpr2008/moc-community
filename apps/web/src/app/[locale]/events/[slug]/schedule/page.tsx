"use client";

import { ArrowLeft, Clock, Coffee, Radio, RefreshCw, Tv, WifiOff } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Link } from "@/i18n/routing";
import {
  fetchFestivalSchedule,
  type FestivalScheduleResponse,
  type ScheduleTrack,
} from "@/lib/events/ops-api";
import {
  formatScheduleClock,
  projectScheduleClient,
  type ProjectedScheduleTrack,
  type ScheduleBlockInput,
  type ScheduleBreakInput,
  type ScheduleTrackInput,
} from "@/lib/events/schedule";
import {
  localDb,
  type LocalFestivalRecord,
  type LocalScheduleBlockRecord,
  type LocalScheduleBreakRecord,
  type LocalScheduleTrackRecord,
} from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const POLL_MS = 30_000;

interface ScheduleViewModel {
  festivalTitle: string;
  festivalStatus: string;
  activeBreak: ScheduleBreakInput | null;
  breaks: ScheduleBreakInput[];
  tracks: ProjectedScheduleTrack[];
  updatedAt: string;
  offline: boolean;
}

function mergeProtected<T extends object>(
  existing: T | undefined,
  incoming: T,
  protectedKeys: Set<string> | undefined,
): T {
  if (!existing || !protectedKeys || protectedKeys.size === 0) return incoming;
  const merged = { ...incoming } as Record<string, unknown>;
  const prev = existing as Record<string, unknown>;
  for (const key of protectedKeys) {
    if (key in prev) {
      merged[key] = prev[key];
    }
  }
  return merged as T;
}

async function persistPublicSchedule(data: FestivalScheduleResponse): Promise<void> {
  const nowIso = new Date().toISOString();
  await localDb.transaction(
    "rw",
    [
      localDb.festivals,
      localDb.modules,
      localDb.schedule_tracks,
      localDb.schedule_blocks,
      localDb.schedule_breaks,
      localDb.sync_outbox,
    ],
    async () => {
      const pending = await localDb.sync_outbox
        .where("status")
        .anyOf("QUEUED", "RETRYING")
        .toArray();
      const protectedFields = new Map<string, Set<string>>();
      const pendingIds = new Map<string, Set<string>>();
      for (const item of pending) {
        const entityKey = `${item.entity_type}:${item.entity_id}`;
        let fieldSet = protectedFields.get(entityKey);
        if (!fieldSet) {
          fieldSet = new Set<string>();
          protectedFields.set(entityKey, fieldSet);
        }
        for (const field of Object.keys(item.payload)) {
          fieldSet.add(field);
        }
        let idSet = pendingIds.get(item.entity_type);
        if (!idSet) {
          idSet = new Set<string>();
          pendingIds.set(item.entity_type, idSet);
        }
        idSet.add(item.entity_id);
      }

      const existingFest = await localDb.festivals.get(data.festival.id);
      const festProtected = protectedFields.get(`Festival:${data.festival.id}`);
      const mergedFest: LocalFestivalRecord = mergeProtected(
        existingFest,
        {
          ...(existingFest ?? { is_published: true }),
          id: data.festival.id,
          slug: data.festival.slug,
          title: data.festival.title,
          title_hi: data.festival.title_hi,
          status: data.festival.status,
          updated_at: nowIso,
        },
        festProtected,
      );
      await localDb.festivals.put(mergedFest);

      const serverTrackIds = new Set<string>();
      const serverBreakIds = new Set<string>();
      const serverBlockIds = new Set<string>();

      for (const tr of data.tracks) {
        serverTrackIds.add(tr.id);
        const existingTrack = await localDb.schedule_tracks.get(tr.id);
        const incomingTrack: LocalScheduleTrackRecord = {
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
          updated_at: nowIso,
        };
        await localDb.schedule_tracks.put(
          mergeProtected(existingTrack, incomingTrack, protectedFields.get(`ScheduleTrack:${tr.id}`)),
        );

        if (tr.activity_module_id && tr.activity_live_status) {
          const existingMod = await localDb.modules.get(tr.activity_module_id);
          const modProtected = protectedFields.get(`ActivityModule:${tr.activity_module_id}`);
          if (existingMod && !modProtected?.has("live_status")) {
            await localDb.modules.put({
              ...existingMod,
              live_status: tr.activity_live_status,
              updated_at: nowIso,
            });
          }
        }

        for (const blk of tr.blocks) {
          serverBlockIds.add(blk.id);
          const existingBlock = await localDb.schedule_blocks.get(blk.id);
          const incomingBlock: LocalScheduleBlockRecord = {
            id: blk.id,
            track_id: blk.track_id,
            category_id: blk.category_id,
            match_id: blk.match_id,
            performance_id: blk.performance_id,
            title: blk.title,
            title_hi: blk.title_hi,
            order_index: blk.order_index,
            duration_minutes: blk.duration_minutes,
            state: blk.state,
            actual_started_at: blk.actual_started_at,
            actual_ended_at: blk.actual_ended_at,
            after_break_id: blk.after_break_id,
            version: blk.version,
            updated_at: nowIso,
          };
          await localDb.schedule_blocks.put(
            mergeProtected(existingBlock, incomingBlock, protectedFields.get(`ScheduleBlock:${blk.id}`)),
          );
        }
      }

      for (const br of data.breaks) {
        serverBreakIds.add(br.id);
        const existingBreak = await localDb.schedule_breaks.get(br.id);
        const incomingBreak: LocalScheduleBreakRecord = {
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
          updated_at: nowIso,
        };
        await localDb.schedule_breaks.put(
          mergeProtected(existingBreak, incomingBreak, protectedFields.get(`ScheduleBreak:${br.id}`)),
        );
      }

      const existingTracks = await localDb.schedule_tracks
        .where("festival_id")
        .equals(data.festival.id)
        .toArray();
      const pendingTrackIds = pendingIds.get("ScheduleTrack");
      const allFestivalTrackIds = new Set(serverTrackIds);
      const staleTrackIds: string[] = [];
      for (const tr of existingTracks) {
        allFestivalTrackIds.add(tr.id);
        if (!serverTrackIds.has(tr.id) && !pendingTrackIds?.has(tr.id)) {
          staleTrackIds.push(tr.id);
        }
      }
      if (staleTrackIds.length > 0) {
        await localDb.schedule_tracks.bulkDelete(staleTrackIds);
      }

      const existingBreaks = await localDb.schedule_breaks
        .where("festival_id")
        .equals(data.festival.id)
        .toArray();
      const pendingBreakIds = pendingIds.get("ScheduleBreak");
      const staleBreakIds = existingBreaks
        .filter((br) => !serverBreakIds.has(br.id) && !pendingBreakIds?.has(br.id))
        .map((br) => br.id);
      if (staleBreakIds.length > 0) {
        await localDb.schedule_breaks.bulkDelete(staleBreakIds);
      }

      if (allFestivalTrackIds.size > 0) {
        const existingBlocks = await localDb.schedule_blocks
          .where("track_id")
          .anyOf(Array.from(allFestivalTrackIds))
          .toArray();
        const pendingBlockIds = pendingIds.get("ScheduleBlock");
        const staleBlockIds = existingBlocks
          .filter((blk) => !serverBlockIds.has(blk.id) && !pendingBlockIds?.has(blk.id))
          .map((blk) => blk.id);
        if (staleBlockIds.length > 0) {
          await localDb.schedule_blocks.bulkDelete(staleBlockIds);
        }
      }
    },
  );
}

function toViewFromServer(data: FestivalScheduleResponse, locale: string): ScheduleViewModel {
  const projected = projectScheduleClient(data.tracks, data.breaks, data.server_now);
  // Preserve server-computed projected times whenever present on each block.
  const serverBlocksById = new Map<string, ScheduleTrack["blocks"][number]>();
  for (const track of data.tracks) {
    for (const block of track.blocks) {
      serverBlocksById.set(block.id, block);
    }
  }
  const mergedTracks: ProjectedScheduleTrack[] = projected.tracks.map((track) => ({
    ...track,
    blocks: track.blocks.map((block) => {
      const serverBlock = serverBlocksById.get(block.id);
      return {
        ...block,
        projected_start_at: serverBlock?.projected_start_at ?? block.projected_start_at,
        projected_end_at: serverBlock?.projected_end_at ?? block.projected_end_at,
      };
    }),
  }));

  return {
    festivalTitle: pickField(locale, data.festival, "title"),
    festivalStatus: data.festival.status,
    activeBreak: data.active_break ?? projected.active_break,
    breaks: projected.breaks,
    tracks: mergedTracks,
    updatedAt: data.server_now,
    offline: false,
  };
}

async function loadFromDexie(slug: string, locale: string): Promise<ScheduleViewModel | null> {
  const fest = await localDb.festivals.where("slug").equals(slug).first();
  if (!fest) return null;
  const [tracks, breaks, modules] = await Promise.all([
    localDb.schedule_tracks.where("festival_id").equals(fest.id).toArray(),
    localDb.schedule_breaks.where("festival_id").equals(fest.id).toArray(),
    localDb.modules.where("festival_id").equals(fest.id).toArray(),
  ]);
  const trackIds = tracks.map((tr) => tr.id);
  const blocks = trackIds.length
    ? await localDb.schedule_blocks.where("track_id").anyOf(trackIds).toArray()
    : [];
  const moduleLiveMap = new Map(modules.map((m) => [m.id, m.live_status ?? null]));
  const blocksByTrack = new Map<string, ScheduleBlockInput[]>();
  for (const blk of blocks) {
    const list = blocksByTrack.get(blk.track_id) ?? [];
    list.push({
      id: blk.id,
      track_id: blk.track_id,
      category_id: blk.category_id ?? null,
      match_id: blk.match_id ?? null,
      performance_id: blk.performance_id ?? null,
      title: blk.title ?? "",
      title_hi: blk.title_hi ?? "",
      order_index: blk.order_index,
      duration_minutes: blk.duration_minutes,
      state: blk.state,
      actual_started_at: blk.actual_started_at ?? null,
      actual_ended_at: blk.actual_ended_at ?? null,
      after_break_id: blk.after_break_id ?? null,
    });
    blocksByTrack.set(blk.track_id, list);
  }
  const trackInputs: ScheduleTrackInput[] = tracks.map((tr) => ({
    id: tr.id,
    festival_id: tr.festival_id,
    activity_module_id: tr.activity_module_id ?? null,
    activity_live_status: tr.activity_module_id ? (moduleLiveMap.get(tr.activity_module_id) ?? null) : null,
    title: tr.title,
    title_hi: tr.title_hi ?? "",
    day_number: tr.day_number,
    default_item_minutes: tr.default_item_minutes,
    state: tr.state,
    planned_start_time: tr.planned_start_time ?? null,
    anchor_started_at: tr.anchor_started_at ?? null,
    active_offset_minutes: tr.active_offset_minutes,
    display_order: tr.display_order,
    blocks: blocksByTrack.get(tr.id) ?? [],
  }));
  const nowIso = new Date().toISOString();
  const projected = projectScheduleClient(trackInputs, breaks, nowIso);
  return {
    festivalTitle: pickField(locale, fest, "title"),
    festivalStatus: fest.status,
    activeBreak: projected.active_break,
    breaks: projected.breaks,
    tracks: projected.tracks,
    updatedAt: nowIso,
    offline: true,
  };
}

function blockBadgeClass(state: ScheduleBlockInput["state"]): string {
  switch (state) {
    case "IN_PROGRESS":
      return "bg-red-600 text-white";
    case "COMPLETED":
      return "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200";
    case "SKIPPED":
      return "bg-muted text-muted-foreground";
    default:
      return "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200";
  }
}

function trackBadgeClass(state: ScheduleTrackInput["state"]): string {
  switch (state) {
    case "RUNNING":
      return "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200";
    case "PAUSED_BREAK":
      return "bg-amber-100 text-amber-900 dark:bg-amber-950/60 dark:text-amber-200";
    case "COMPLETED":
      return "bg-muted text-muted-foreground";
    default:
      return "bg-secondary text-secondary-foreground";
  }
}

export default function EventSchedulePage() {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  const t = useTranslations("schedule");
  const tLive = useTranslations("live");
  const locale = useLocale();

  const [data, setData] = useState<ScheduleViewModel | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [selectedDay, setSelectedDay] = useState<number | "ALL">("ALL");

  const load = useCallback(async () => {
    if (!slug) return;
    let resolved = false;
    if (typeof navigator === "undefined" || navigator.onLine) {
      const res = await fetchFestivalSchedule(slug).catch(() => null);
      if (res && res.ok && res.data) {
        resolved = true;
        setNotFound(false);
        setData(toViewFromServer(res.data, locale));
        await persistPublicSchedule(res.data).catch(() => {});
      } else if (res && res.status === 404) {
        setNotFound(true);
        setData(null);
        setLoading(false);
        return;
      }
    }
    if (!resolved) {
      const cached = await loadFromDexie(slug, locale).catch(() => null);
      if (cached) {
        setNotFound(false);
        setData(cached);
      }
    }
    setLoading(false);
  }, [slug, locale]);

  useEffect(() => {
    let active = true;
    async function init() {
      if (!slug) return;
      let resolved = false;
      if (typeof navigator === "undefined" || navigator.onLine) {
        const res = await fetchFestivalSchedule(slug).catch(() => null);
        if (!active) return;
        if (res && res.ok && res.data) {
          resolved = true;
          setNotFound(false);
          setData(toViewFromServer(res.data, locale));
          await persistPublicSchedule(res.data).catch(() => {});
        } else if (res && res.status === 404) {
          setNotFound(true);
          setData(null);
          setLoading(false);
          return;
        }
      }
      if (!resolved) {
        const cached = await loadFromDexie(slug, locale).catch(() => null);
        if (active && cached) {
          setNotFound(false);
          setData(cached);
        }
      }
      if (active) setLoading(false);
    }
    void init();

    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void init();
    }, POLL_MS);
    const onVisible = () => {
      if (document.visibilityState === "visible") void init();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      active = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [slug, locale]);

  const days = useMemo(() => {
    if (!data) return [] as number[];
    const set = new Set<number>();
    for (const tr of data.tracks) set.add(tr.day_number);
    for (const br of data.breaks) set.add(br.day_number);
    return Array.from(set).sort((a, b) => a - b);
  }, [data]);

  const activeDay: number | "ALL" =
    days.length > 1 ? (selectedDay === "ALL" || days.includes(selectedDay) ? selectedDay : days[0]) : "ALL";

  const visibleTracks = useMemo(() => {
    if (!data) return [];
    if (activeDay === "ALL") return data.tracks;
    return data.tracks.filter((tr) => tr.day_number === activeDay);
  }, [data, activeDay]);

  const visibleBreaks = useMemo(() => {
    if (!data) return [];
    if (activeDay === "ALL") return data.breaks;
    return data.breaks.filter((br) => br.day_number === activeDay);
  }, [data, activeDay]);

  const activeBreak = useMemo(() => {
    if (!data) return null;
    const found = visibleBreaks.find((br) => br.state === "ACTIVE");
    if (found) return found;
    if (activeDay === "ALL") return data.activeBreak;
    return null;
  }, [data, visibleBreaks, activeDay]);

  if (loading && !data) {
    return (
      <div className="space-y-4">
        <div className="h-24 animate-pulse rounded-xl border border-border bg-card" />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="h-64 animate-pulse rounded-xl border border-border bg-card" />
          <div className="h-64 animate-pulse rounded-xl border border-border bg-card" />
          <div className="h-64 animate-pulse rounded-xl border border-border bg-card" />
        </div>
      </div>
    );
  }

  if (notFound || (!data && !loading)) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-base text-muted-foreground">{t("notFound")}</p>
        <Link
          href={`/events/${slug}`}
          className="mt-4 inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold text-primary hover:bg-muted"
        >
          <ArrowLeft className="h-4 w-4" />
          {t("backToEvent")}
        </Link>
      </div>
    );
  }

  const updatedClock = formatScheduleClock(data?.updatedAt, locale);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link
            href={`/events/${slug}`}
            className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-4 w-4" />
            {t("backToEvent")}
          </Link>
          <h1 className="font-heading text-2xl font-extrabold text-foreground sm:text-3xl">
            {t("publicTitle")}
          </h1>
          <p className="mt-1 text-base text-muted-foreground">
            {data?.festivalTitle ? `${data.festivalTitle} · ` : ""}
            {t("publicSubtitle")}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border bg-card px-4 text-base font-semibold hover:border-primary"
          >
            <RefreshCw className="h-4 w-4" />
            {t("refresh")}
          </button>
          <Link
            href={`/events/${slug}/tv`}
            className="inline-flex min-h-12 items-center gap-2 rounded-lg bg-primary px-4 text-base font-semibold text-primary-foreground hover:opacity-95"
          >
            <Tv className="h-4 w-4" />
            {t("openTv")}
          </Link>
        </div>
      </div>

      {data?.offline && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-base font-medium text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100"
        >
          <WifiOff className="h-5 w-5 shrink-0" />
          <span>{t("offlineNotice")}</span>
        </div>
      )}

      {updatedClock && (
        <p className="text-sm font-medium text-muted-foreground">
          {t("lastUpdated", { time: updatedClock })}
        </p>
      )}

      {activeBreak && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-amber-500 bg-amber-100 px-5 py-4 text-amber-950 dark:border-amber-500 dark:bg-amber-950/60 dark:text-amber-100"
        >
          <div className="flex items-center gap-3">
            <Coffee className="h-7 w-7 shrink-0" />
            <div>
              <p className="text-lg font-extrabold">
                {t("lunchBannerTitle", {
                  title: pickField(locale, activeBreak, "title") || t("breakTitleDefault"),
                })}
              </p>
              <p className="text-base">
                {t("lunchBannerPlanned", { minutes: activeBreak.planned_duration_minutes })}
              </p>
            </div>
          </div>
          <span className="rounded-full bg-amber-600 px-3 py-1 text-sm font-bold text-white">
            {t(`breakState.${activeBreak.state}`)}
          </span>
        </div>
      )}

      {!activeBreak && visibleBreaks.some((b) => b.state === "PLANNED") && (
        <div className="flex flex-wrap gap-2">
          {visibleBreaks
            .filter((b) => b.state === "PLANNED")
            .map((brk) => (
              <span
                key={brk.id}
                className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-amber-300 bg-amber-50 px-4 text-base font-medium text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100"
              >
                <Coffee className="h-4 w-4 shrink-0" />
                {pickField(locale, brk, "title") || t("breakTitleDefault")} ·{" "}
                {t("minutesShort", { minutes: brk.planned_duration_minutes })}
              </span>
            ))}
        </div>
      )}

      {days.length > 1 && (
        <div className="flex flex-wrap gap-2" role="tablist" aria-label={t("publicTitle")}>
          <button
            type="button"
            role="tab"
            aria-selected={activeDay === "ALL"}
            onClick={() => setSelectedDay("ALL")}
            className={cn(
              "min-h-12 rounded-xl border px-4 text-base font-semibold transition-colors",
              activeDay === "ALL"
                ? "border-primary bg-primary text-primary-foreground"
                : "border-border bg-card hover:border-primary",
            )}
          >
            {t("allDays")}
          </button>
          {days.map((day) => (
            <button
              key={day}
              type="button"
              role="tab"
              aria-selected={activeDay === day}
              onClick={() => setSelectedDay(day)}
              className={cn(
                "min-h-12 rounded-xl border px-4 text-base font-semibold transition-colors",
                activeDay === day
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card hover:border-primary",
              )}
            >
              {t("dayLabel", { day })}
            </button>
          ))}
        </div>
      )}

      {visibleTracks.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center">
          <p className="text-base text-muted-foreground">{t("emptyPublic")}</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-3">
          {visibleTracks.map((track) => {
            const isModuleLive = track.activity_live_status === "LIVE";
            return (
              <section
                key={track.id}
                className={cn(
                  "flex flex-col rounded-2xl border bg-card shadow-xs",
                  isModuleLive ? "border-red-500/70 ring-1 ring-red-500/30" : "border-border",
                )}
              >
                <div className="space-y-2 border-b border-border p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="font-heading text-lg font-extrabold text-foreground">
                      {pickField(locale, track, "title")}
                    </h2>
                    {isModuleLive && (
                      <span className="inline-flex items-center gap-1.5 rounded-full bg-red-600 px-2.5 py-0.5 text-xs font-bold text-white">
                        <Radio className="h-3.5 w-3.5 animate-pulse" />
                        {tLive("liveNowBadge")}
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <span
                      className={cn(
                        "rounded-full px-2.5 py-0.5 font-semibold",
                        trackBadgeClass(track.state),
                      )}
                    >
                      {t(`trackState.${track.state}`)}
                    </span>
                    {days.length > 1 && (
                      <span className="rounded-full bg-muted px-2.5 py-0.5 font-medium text-muted-foreground">
                        {t("dayLabel", { day: track.day_number })}
                      </span>
                    )}
                    {(track.active_offset_minutes ?? 0) !== 0 && (
                      <span className="rounded-full bg-muted px-2.5 py-0.5 font-medium text-muted-foreground tabular-nums">
                        {t("offsetLabel", {
                          minutes:
                            (track.active_offset_minutes ?? 0) > 0
                              ? `+${track.active_offset_minutes}`
                              : String(track.active_offset_minutes),
                        })}
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex-1 space-y-2.5 p-4">
                  {track.blocks.length === 0 ? (
                    <p className="text-base text-muted-foreground">{t("emptyBlocks")}</p>
                  ) : (
                    track.blocks.map((block, idx) => {
                      const startText = formatScheduleClock(block.projected_start_at, locale);
                      const endText = formatScheduleClock(block.projected_end_at, locale);
                      const timeText = startText
                        ? endText && endText !== startText
                          ? `${startText} – ${endText}`
                          : startText
                        : t("timeTba");
                      return (
                        <article
                          key={block.id}
                          className={cn(
                            "rounded-xl border p-3.5",
                            block.state === "IN_PROGRESS"
                              ? "border-red-500/70 bg-red-50/70 dark:bg-red-950/30"
                              : block.state === "COMPLETED"
                                ? "border-border bg-muted/40 opacity-80"
                                : "border-border bg-background",
                          )}
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <p className="min-w-0 flex-1 text-base font-bold text-foreground">
                              <span className="mr-1.5 text-muted-foreground tabular-nums">
                                #{idx + 1}
                              </span>
                              {pickField(locale, block, "title") || "—"}
                            </p>
                            <span
                              className={cn(
                                "inline-flex shrink-0 items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold",
                                blockBadgeClass(block.state),
                              )}
                            >
                              {block.state === "IN_PROGRESS" && (
                                <Radio className="h-3 w-3 animate-pulse" />
                              )}
                              {t(`blockState.${block.state}`)}
                            </span>
                          </div>

                          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
                            <span className="inline-flex items-center gap-1 font-medium tabular-nums">
                              <Clock className="h-4 w-4 shrink-0" />
                              {timeText}
                            </span>
                            <span className="tabular-nums">
                              {t("minutesShort", { minutes: block.duration_minutes })}
                            </span>
                            {block.after_break_id && (
                              <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                                {t("afterBreakBadge")}
                              </span>
                            )}
                          </div>
                        </article>
                      );
                    })
                  )}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
