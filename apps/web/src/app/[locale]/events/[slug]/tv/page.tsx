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
  type ScheduleTrackInput,
} from "@/lib/events/schedule";
import { localDb } from "@/lib/offline/db";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const POLL_MS = 20_000;

interface TvScheduleState {
  festivalTitle: string;
  activeBreak: ScheduleBreakInput | null;
  tracks: ProjectedScheduleTrack[];
}

function buildTvSchedule(data: FestivalScheduleResponse, locale: string): TvScheduleState {
  const projected = projectScheduleClient(
    data.tracks as unknown as ScheduleTrackInput[],
    data.breaks as unknown as ScheduleBreakInput[],
    data.server_now,
  );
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
    activeBreak: (data.active_break as unknown as ScheduleBreakInput | null) ?? projected.active_break,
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
      }
    }

    if (anyLiveSuccess) {
      setOffline(false);
      setLoading(false);
      return;
    }

    // Offline fallback from Dexie v6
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
        breaks as unknown as ScheduleBreakInput[],
        new Date().toISOString(),
      );
      setSchedule({
        festivalTitle: pickField(locale, fest, "title"),
        activeBreak: projected.active_break,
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

  const activeBlocks = useMemo(() => {
    if (!schedule) return [] as Array<{ track: ProjectedScheduleTrack; block: ProjectedScheduleTrack["blocks"][number] }>;
    const items: Array<{ track: ProjectedScheduleTrack; block: ProjectedScheduleTrack["blocks"][number] }> = [];
    for (const track of schedule.tracks) {
      for (const block of track.blocks) {
        if (block.state === "IN_PROGRESS") {
          items.push({ track, block });
        }
      }
    }
    return items;
  }, [schedule]);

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

      {/* Lunch Break Banner */}
      {schedule?.activeBreak && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border-2 border-amber-400 bg-amber-500 px-6 py-5 text-slate-950 shadow-lg"
        >
          <div className="flex items-center gap-4">
            <Coffee className="h-10 w-10 shrink-0" />
            <div>
              <p className="text-2xl font-extrabold sm:text-3xl">
                {t("lunchBannerTitle", {
                  title: pickField(locale, schedule.activeBreak, "title") || t("breakTitleDefault"),
                })}
              </p>
              <p className="text-lg font-semibold">
                {t("lunchBannerPlanned", {
                  minutes: schedule.activeBreak.planned_duration_minutes,
                })}
              </p>
            </div>
          </div>
          <span className="rounded-full bg-slate-950 px-4 py-1.5 text-base font-extrabold text-amber-300">
            {t(`breakState.${schedule.activeBreak.state}`)}
          </span>
        </div>
      )}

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
                    {item.score_summary && (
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
                        <span className="rounded-full bg-red-600 px-2.5 py-0.5 text-xs font-bold text-white">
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
