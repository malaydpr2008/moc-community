"use client";

import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import {
  fetchFestivalSchedule,
  type FestivalScheduleResponse,
  type ScheduleTrack,
} from "@/lib/events/ops-api";
import {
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

const POLL_MS = 30_000;

export interface ScheduleViewModel {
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

/** The event's schedule: from the server every 30 seconds, else the copy on this phone. */
export function useEventSchedule(slug: string) {
  const locale = useLocale();
  const [data, setData] = useState<ScheduleViewModel | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);

  const load = useCallback(
    async (isActive: () => boolean = () => true) => {
      if (!slug) return;
      let resolved = false;
      if (typeof navigator === "undefined" || navigator.onLine) {
        const res = await fetchFestivalSchedule(slug).catch(() => null);
        if (!isActive()) return;
        if (res?.ok && res.data) {
          resolved = true;
          setNotFound(false);
          setData(toViewFromServer(res.data, locale));
          await persistPublicSchedule(res.data).catch(() => {});
        } else if (res?.status === 404) {
          setNotFound(true);
          setData(null);
          setLoading(false);
          return;
        }
      }
      if (!resolved) {
        const cached = await loadFromDexie(slug, locale).catch(() => null);
        if (isActive() && cached) {
          setNotFound(false);
          setData(cached);
        }
      }
      if (isActive()) setLoading(false);
    },
    [slug, locale],
  );

  useEffect(() => {
    let active = true;
    const isActive = () => active;
    void load(isActive);
    const onVisible = () => {
      if (document.visibilityState === "visible") void load(isActive);
    };
    const timer = window.setInterval(onVisible, POLL_MS);
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      active = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [load]);

  return { data, loading, notFound, reload: load };
}
