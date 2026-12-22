"use client";

import type { EventNotice, LiveItem } from "@moc-community/api-client";
import {
  AlertTriangle,
  ArrowLeft,
  CalendarClock,
  Clock,
  Coffee,
  Maximize2,
  Radio,
  RefreshCw,
  WifiOff,
} from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { Link } from "@/i18n/routing";
import { sideName } from "@/lib/draw";
import { fetchLiveFeed } from "@/lib/events/api";
import {
  fetchFestivalSchedule,
  type FestivalScheduleResponse,
  type LiveModuleSummary,
} from "@/lib/events/ops-api";
import {
  formatScheduleClock,
  projectScheduleClient,
  type ProjectedScheduleTrack,
  type ScheduleBlockInput,
  type ScheduleBreakInput,
} from "@/lib/events/schedule";
import {
  localDb,
  type LocalFestivalRecord,
  type LocalScheduleBlockRecord,
  type LocalScheduleBreakRecord,
  type LocalScheduleTrackRecord,
} from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { rallyLiveFrom } from "@/lib/rally";
import { cn } from "@/lib/utils";

const POLL_MS = 20_000;

/** Spec 032: the running set, in big figures, of a match scored point by point. */
function TvRally({ payload, names }: { payload: unknown; names: [string, string] }) {
  const t = useTranslations("rally");
  const live = rallyLiveFrom(payload);
  if (!live) return null;
  return (
    <div className="mt-3 space-y-2">
      <p className="text-xl font-bold text-slate-200">
        {t("setN", { n: live.set })} · {t("setsWon", { a: live.sets_won_a, b: live.sets_won_b })}
      </p>
      {([live.a, live.b] as const).map((score, i) => (
        <p key={i} className="flex items-center justify-between gap-4 text-3xl font-extrabold text-white">
          <span className="min-w-0 truncate">
            {names[i]}
            {live.serving === (i === 0 ? "A" : "B") && <span className="ml-3 text-xl font-bold text-amber-300">{t("serving")}</span>}
          </span>
          <span className="text-6xl tabular-nums text-amber-300">{score}</span>
        </p>
      ))}
    </div>
  );
}

interface TvScheduleState {
  festivalTitle: string;
  activeBreak: ScheduleBreakInput | null;
  breaks: ScheduleBreakInput[];
  tracks: ProjectedScheduleTrack[];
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
        protectedFields.get(`Festival:${data.festival.id}`),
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

function buildTvSchedule(data: FestivalScheduleResponse, locale: string): TvScheduleState {
  const projected = projectScheduleClient(data.tracks, data.breaks, data.server_now);
  const serverBlocksById = new Map<string, { projected_start_at: string | null; projected_end_at: string | null }>();
  for (const track of data.tracks) {
    for (const block of track.blocks) {
      serverBlocksById.set(block.id, {
        projected_start_at: block.projected_start_at,
        projected_end_at: block.projected_end_at,
      });
    }
  }
  return {
    festivalTitle: pickField(locale, data.festival, "title"),
    activeBreak: data.active_break ?? projected.active_break,
    breaks: projected.breaks,
    tracks: projected.tracks.map((tr) => ({
      ...tr,
      blocks: tr.blocks.map((blk) => {
        const s = serverBlocksById.get(blk.id);
        return {
          ...blk,
          projected_start_at: s?.projected_start_at ?? blk.projected_start_at,
          projected_end_at: s?.projected_end_at ?? blk.projected_end_at,
        };
      }),
    })),
  };
}

export default function EventTvPage() {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  const t = useTranslations("schedule");
  const tLive = useTranslations("live");
  const locale = useLocale();

  const [festivalTitle, setFestivalTitle] = useState("");
  const [liveModules, setLiveModules] = useState<LiveModuleSummary[]>([]);
  const [liveFeedLoaded, setLiveFeedLoaded] = useState(false);
  const [liveItems, setLiveItems] = useState<LiveItem[]>([]);
  const [notices, setNotices] = useState<EventNotice[]>([]);
  const [schedule, setSchedule] = useState<TvScheduleState | null>(null);
  const [offline, setOffline] = useState(false);
  const [lastUpdatedIso, setLastUpdatedIso] = useState<string>("");
  const [clockIso, setClockIso] = useState<string>("");
  const [loading, setLoading] = useState(true);

  const feedVersionRef = useRef<string | undefined>(undefined);

  const refreshAll = useCallback(async () => {
    if (!slug) return;
    let anyLiveSuccess = false;

    if (typeof navigator === "undefined" || navigator.onLine) {
      const [feedRes, schedRes] = await Promise.all([
        fetchLiveFeed(slug, feedVersionRef.current).catch(() => null),
        fetchFestivalSchedule(slug).catch(() => null),
      ]);

      if (feedRes && feedRes.ok && feedRes.data) {
        anyLiveSuccess = true;
        setLiveFeedLoaded(true);
        if (!feedRes.data.unchanged) {
          feedVersionRef.current = feedRes.data.version;
          setLiveModules(feedRes.data.live_modules ?? []);
          setLiveItems(feedRes.data.live ?? []);
          setNotices((feedRes.data.notices ?? []).filter((n) => n.important));
        }
      }

      if (schedRes && schedRes.ok && schedRes.data) {
        anyLiveSuccess = true;
        const tvSched = buildTvSchedule(schedRes.data, locale);
        setSchedule(tvSched);
        setFestivalTitle(tvSched.festivalTitle);
        setLastUpdatedIso(schedRes.data.server_now);
        await persistPublicSchedule(schedRes.data).catch(() => {});
      }
    }

    if (anyLiveSuccess) {
      setOffline(false);
      setLoading(false);
      return;
    }

    // Offline fallback from Dexie v6
    setLiveFeedLoaded(false);
    const fest = await localDb.festivals.where("slug").equals(slug).first().catch(() => null);
    if (fest) {
      setFestivalTitle(pickField(locale, fest, "title"));
      const [mods, tracks, breaks] = await Promise.all([
        localDb.modules.where("festival_id").equals(fest.id).toArray().catch(() => []),
        localDb.schedule_tracks.where("festival_id").equals(fest.id).toArray().catch(() => []),
        localDb.schedule_breaks.where("festival_id").equals(fest.id).toArray().catch(() => []),
      ]);
      const trackIds = tracks.map((tr) => tr.id);
      const blocks = trackIds.length
        ? await localDb.schedule_blocks.where("track_id").anyOf(trackIds).toArray().catch(() => [])
        : [];
      const modLive = new Map(mods.map((m) => [m.id, m.live_status ?? null]));
      setLiveModules(
        mods
          .filter((m) => m.live_status === "LIVE")
          .map((m) => ({
            id: m.id,
            name: m.name,
            name_hi: m.name_hi ?? "",
            slug: m.slug,
            kind: m.kind,
            template_type: m.template_type,
            live_status: m.live_status ?? "LIVE",
            live_started_at: m.live_started_at ?? null,
            live_ended_at: m.live_ended_at ?? null,
          })),
      );
      const blocksByTrack = new Map<string, ScheduleBlockInput[]>();
      for (const blk of blocks) {
        const list = blocksByTrack.get(blk.track_id) ?? [];
        list.push({
          id: blk.id,
          track_id: blk.track_id,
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
      const projected = projectScheduleClient(
        tracks.map((tr) => ({
          id: tr.id,
          festival_id: tr.festival_id,
          activity_module_id: tr.activity_module_id ?? null,
          activity_live_status: tr.activity_module_id ? (modLive.get(tr.activity_module_id) ?? null) : null,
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
        })),
        breaks,
        new Date().toISOString(),
      );
      setSchedule({
        festivalTitle: pickField(locale, fest, "title"),
        activeBreak: projected.active_break,
        breaks: projected.breaks,
        tracks: projected.tracks,
      });
      setLastUpdatedIso(new Date().toISOString());
    }
    setOffline(true);
    setLoading(false);
  }, [slug, locale]);

  useEffect(() => {
    setClockIso(new Date().toISOString());
    void refreshAll();
    const pollTimer = window.setInterval(() => {
      if (document.visibilityState === "visible") void refreshAll();
    }, POLL_MS);
    const clockTimer = window.setInterval(() => {
      setClockIso(new Date().toISOString());
    }, 15_000);
    const onVisible = () => {
      if (document.visibilityState === "visible") void refreshAll();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearInterval(pollTimer);
      window.clearInterval(clockTimer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refreshAll]);

  const days = useMemo(() => {
    if (!schedule) return [] as number[];
    const set = new Set<number>();
    for (const tr of schedule.tracks) set.add(tr.day_number);
    for (const br of schedule.breaks) set.add(br.day_number);
    return Array.from(set).sort((a, b) => a - b);
  }, [schedule]);

  const activeBreaks = useMemo(() => {
    if (!schedule) return [] as ScheduleBreakInput[];
    const fromList = schedule.breaks.filter((br) => br.state === "ACTIVE");
    const candidates =
      fromList.length > 0
        ? fromList
        : schedule.activeBreak
          ? [schedule.activeBreak]
          : [];
    if (days.length <= 1) return candidates;
    const activeTrackDays = new Set(
      schedule.tracks
        .filter((tr) => tr.state === "RUNNING" || tr.state === "PAUSED_BREAK")
        .map((tr) => tr.day_number),
    );
    return activeTrackDays.size > 0
      ? candidates.filter((br) => activeTrackDays.has(br.day_number))
      : candidates;
  }, [schedule, days]);

  const activeBlocks = useMemo(() => {
    if (!schedule) {
      return [] as Array<{
        track: ProjectedScheduleTrack;
        block: ProjectedScheduleTrack["blocks"][number];
      }>;
    }
    const liveModIds = new Set(liveModules.map((m) => m.id));
    const items: Array<{
      track: ProjectedScheduleTrack;
      block: ProjectedScheduleTrack["blocks"][number];
    }> = [];
    for (const track of schedule.tracks) {
      const isTrackLive = track.activity_module_id
        ? track.activity_live_status === "LIVE" &&
          (!liveFeedLoaded || liveModIds.has(track.activity_module_id))
        : track.state === "RUNNING";
      if (!isTrackLive) continue;
      for (const block of track.blocks) {
        if (block.state === "IN_PROGRESS") {
          items.push({ track, block });
        }
      }
    }
    return items;
  }, [schedule, liveModules, liveFeedLoaded]);

  const upNextTracks = useMemo(() => {
    if (!schedule) return [];
    return schedule.tracks
      .map((track) => ({
        track,
        queued: track.blocks.filter((b) => b.state === "QUEUED").slice(0, 3),
      }))
      .filter((entry) => entry.queued.length > 0);
  }, [schedule]);

  const hasLiveSpotlight = liveModules.length > 0 || liveItems.length > 0 || activeBlocks.length > 0;
  const nowClock = formatScheduleClock(clockIso, locale);
  const updatedClock = formatScheduleClock(lastUpdatedIso, locale);

  const toggleFullscreen = () => {
    if (typeof document === "undefined") return;
    if (!document.fullscreenElement) {
      void document.documentElement.requestFullscreen?.().catch(() => {});
    } else {
      void document.exitFullscreen?.().catch(() => {});
    }
  };

  return (
    <div
      onDoubleClick={toggleFullscreen}
      className="min-h-[75vh] space-y-6 rounded-3xl bg-slate-950 p-5 text-slate-50 shadow-xl sm:p-8"
    >
      {/* Top Venue Bar */}
      <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-5">
        <div className="min-w-0">
          <p className="flex items-center gap-2 text-sm font-bold uppercase tracking-wider text-red-400">
            <Radio className="h-4 w-4 animate-pulse" />
            {t("tvTitle")}
          </p>
          <h1 className="mt-1 truncate font-heading text-2xl font-extrabold text-white sm:text-4xl">
            {festivalTitle || slug}
          </h1>
          <p className="mt-1 text-base text-slate-300">{t("tvSubtitle")}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {nowClock && (
            <span className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-slate-900 px-4 text-xl font-extrabold text-white tabular-nums">
              <Clock className="h-5 w-5 text-amber-400" />
              {nowClock}
            </span>
          )}
          <button
            type="button"
            onClick={() => void refreshAll()}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-4 text-base font-semibold text-white hover:border-slate-500"
          >
            <RefreshCw className="h-4 w-4" />
            {t("refresh")}
          </button>
          <button
            type="button"
            onClick={toggleFullscreen}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-4 text-base font-semibold text-white hover:border-slate-500"
          >
            <Maximize2 className="h-4 w-4" />
            {tLive("tv.fullscreen")}
          </button>
          <Link
            href={`/events/${slug}/schedule`}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-4 text-base font-semibold text-white hover:border-slate-500"
          >
            <CalendarClock className="h-4 w-4" />
            {t("openPublic")}
          </Link>
          <Link
            href={`/events/${slug}`}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-slate-700 bg-slate-900 px-4 text-base font-semibold text-slate-200 hover:border-slate-500"
          >
            <ArrowLeft className="h-4 w-4" />
            {t("backToEvent")}
          </Link>
        </div>
      </header>

      {offline && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-amber-500/60 bg-amber-950/70 px-4 py-3 text-base font-semibold text-amber-100"
        >
          <WifiOff className="h-5 w-5 shrink-0" />
          {t("offlineNotice")}
        </div>
      )}

      {/* Lunch Break Banner (scoped and labeled by day for multi-day events) */}
      {activeBreaks.map((brk) => (
        <div
          key={brk.id}
          role="status"
          className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 border-amber-400 bg-amber-500 px-6 py-5 text-slate-950 shadow-lg"
        >
          <div className="flex items-center gap-4">
            <Coffee className="h-10 w-10 shrink-0" />
            <div>
              {days.length > 1 && (
                <p className="text-sm font-extrabold uppercase tracking-wide text-slate-900/80">
                  {t("breakDayLabel", { day: brk.day_number })}
                </p>
              )}
              <p className="text-2xl font-extrabold sm:text-3xl">
                {t("lunchBannerTitle", {
                  title: pickField(locale, brk, "title") || t("breakTitleDefault"),
                })}
              </p>
              <p className="text-lg font-semibold">
                {t("lunchBannerPlanned", {
                  minutes: brk.planned_duration_minutes,
                })}
              </p>
            </div>
          </div>
          <span className="rounded-full bg-slate-950 px-4 py-1.5 text-base font-extrabold text-amber-300">
            {t(`breakState.${brk.state}`)}
          </span>
        </div>
      ))}

      {/* Important Notices */}
      {notices.length > 0 && (
        <div className="space-y-2">
          {notices.map((notice) => (
            <div
              key={notice.id}
              className="flex items-center gap-3 rounded-xl border border-red-500/70 bg-red-950/80 px-5 py-3 text-lg font-bold text-red-100"
            >
              <AlertTriangle className="h-6 w-6 shrink-0 text-red-400" />
              <span>{pickField(locale, notice, "text")}</span>
            </div>
          ))}
        </div>
      )}

      {loading && !hasLiveSpotlight && !schedule ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="h-44 animate-pulse rounded-2xl bg-slate-900" />
          <div className="h-44 animate-pulse rounded-2xl bg-slate-900" />
        </div>
      ) : (
        <>
          {/* Live Now Spotlight */}
          <section className="space-y-4">
            <h2 className="flex items-center gap-2 text-2xl font-extrabold text-white">
              <Radio className="h-6 w-6 animate-pulse text-red-500" />
              {t("liveNow")}
            </h2>

            {liveModules.length > 0 && (
              <div className="flex flex-wrap gap-3">
                {liveModules.map((mod) => (
                  <span
                    key={mod.id}
                    className="inline-flex min-h-12 items-center gap-2 rounded-full border border-red-400/80 bg-red-600 px-5 py-2 text-lg font-extrabold text-white shadow-sm"
                  >
                    <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-white" />
                    {pickField(locale, mod, "name")}
                  </span>
                ))}
              </div>
            )}

            {liveItems.length > 0 && (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {liveItems.map((item) => (
                  <article
                    key={item.id}
                    className="rounded-2xl border-2 border-red-500/80 bg-slate-900 p-5 shadow-md"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-bold text-red-300">
                      <span>
                        {pickField(locale, item, "module_name")} ·{" "}
                        {pickField(locale, item, "category_name")}
                      </span>
                      {item.place && (
                        <span className="rounded-full bg-slate-800 px-3 py-0.5 text-slate-200">
                          {item.place}
                        </span>
                      )}
                    </div>
                    <p className="mt-2 text-2xl font-extrabold text-white">
                      {item.kind === "match"
                        ? `${sideName(item.side_a_name, locale)} vs ${sideName(item.side_b_name, locale)}`
                        : item.performer_name || pickField(locale, item, "title_or_topic")}
                    </p>
                    <TvRally payload={item.score_payload} names={[sideName(item.side_a_name, locale), sideName(item.side_b_name, locale)]} />
                    {item.score_summary && !rallyLiveFrom(item.score_payload) && (
                      <p className="mt-2 font-mono text-2xl font-extrabold text-amber-300 tabular-nums">
                        {item.score_summary}
                      </p>
                    )}
                  </article>
                ))}
              </div>
            )}

            {activeBlocks.length > 0 && (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-3">
                {activeBlocks.map(({ track, block }) => (
                  <article
                    key={block.id}
                    className="rounded-2xl border border-red-400/60 bg-slate-900 p-4"
                  >
                    <p className="text-sm font-bold text-red-300">
                      {pickField(locale, track, "title")}
                    </p>
                    <p className="mt-1 text-xl font-extrabold text-white">
                      {pickField(locale, block, "title") || "—"}
                    </p>
                    <p className="mt-1 text-base text-slate-300 tabular-nums">
                      {formatScheduleClock(block.projected_start_at, locale) || t("timeTba")} ·{" "}
                      {t("minutesShort", { minutes: block.duration_minutes })}
                    </p>
                  </article>
                ))}
              </div>
            )}

            {!hasLiveSpotlight && (
              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-6 text-lg text-slate-300">
                {t("noLiveNow")}
              </div>
            )}
          </section>

          {/* Parallel Up Next Queue */}
          <section className="space-y-4">
            <h2 className="flex items-center gap-2 text-2xl font-extrabold text-white">
              <Clock className="h-6 w-6 text-amber-400" />
              {t("upNext")}
            </h2>

            {upNextTracks.length === 0 ? (
              <div className="rounded-2xl border border-slate-800 bg-slate-900 p-6 text-lg text-slate-300">
                {t("noUpNext")}
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 xl:grid-cols-3">
                {upNextTracks.map(({ track, queued }) => (
                  <section
                    key={track.id}
                    className={cn(
                      "rounded-2xl border bg-slate-900 p-5",
                      track.activity_live_status === "LIVE"
                        ? "border-red-500/70"
                        : "border-slate-800",
                    )}
                  >
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
                      <h3 className="text-xl font-extrabold text-white">
                        {pickField(locale, track, "title")}
                      </h3>
                      {track.activity_live_status === "LIVE" && (
                        <span className="rounded-full bg-red-600 px-2.5 py-0.5 text-sm font-bold text-white">
                          {tLive("liveNowBadge")}
                        </span>
                      )}
                    </div>
                    <ol className="space-y-3">
                      {queued.map((block) => (
                        <li
                          key={block.id}
                          className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5"
                        >
                          <p className="text-lg font-bold text-slate-100">
                            {pickField(locale, block, "title") || "—"}
                          </p>
                          <div className="mt-1 flex flex-wrap items-center gap-3 text-base text-slate-300 tabular-nums">
                            <span>
                              {formatScheduleClock(block.projected_start_at, locale) || t("timeTba")}
                            </span>
                            <span>{t("minutesShort", { minutes: block.duration_minutes })}</span>
                            {block.after_break_id && (
                              <span className="rounded bg-amber-500/20 px-2 py-0.5 text-sm font-semibold text-amber-300">
                                {t("afterBreakBadge")}
                              </span>
                            )}
                          </div>
                        </li>
                      ))}
                    </ol>
                  </section>
                ))}
              </div>
            )}
          </section>
        </>
      )}

      <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-4 text-sm text-slate-400">
        <span>{t("tvFooter")}</span>
        {updatedClock && <span>{t("lastUpdated", { time: updatedClock })}</span>}
      </footer>
    </div>
  );
}
