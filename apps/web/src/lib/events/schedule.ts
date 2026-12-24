/**
 * Spec 024 (Wave 2): Pure client-side parallel schedule projection helper.
 * Mirrors apps/api/events/services/schedule.py for instant offline updates.
 */

export type ScheduleTrackState = "NOT_STARTED" | "RUNNING" | "PAUSED_BREAK" | "COMPLETED";
export type ScheduleBlockState = "QUEUED" | "IN_PROGRESS" | "COMPLETED" | "SKIPPED";
export type ScheduleBreakState = "PLANNED" | "ACTIVE" | "RESUMED";

export interface ScheduleBreakInput {
  id: string;
  day_number: number;
  title: string;
  title_hi?: string;
  planned_duration_minutes: number;
  state: ScheduleBreakState;
  actual_started_at?: string | null;
  actual_resumed_at?: string | null;
  display_order?: number;
}

export interface ScheduleBlockInput {
  id: string;
  track_id?: string;
  category_id?: string | null;
  match_id?: string | null;
  performance_id?: string | null;
  title?: string;
  title_hi?: string;
  order_index: number;
  duration_minutes: number;
  state: ScheduleBlockState;
  actual_started_at?: string | null;
  actual_ended_at?: string | null;
  after_break_id?: string | null;
  projected_start_at?: string | null;
  projected_end_at?: string | null;
  /** Of a stage programme: who is on stage now. Missing in a copy that this phone kept. */
  on_stage?: string;
}

export interface ScheduleTrackInput {
  id: string;
  festival_id?: string;
  activity_module_id?: string | null;
  activity_live_status?: string | null;
  title: string;
  title_hi?: string;
  day_number: number;
  default_item_minutes: number;
  state: ScheduleTrackState;
  planned_start_time?: string | null;
  anchor_started_at?: string | null;
  active_offset_minutes?: number;
  display_order?: number;
  blocks: ScheduleBlockInput[];
}

export interface ProjectedScheduleBlock extends ScheduleBlockInput {
  projected_start_at: string | null;
  projected_end_at: string | null;
}

export interface ProjectedScheduleTrack extends Omit<ScheduleTrackInput, "blocks"> {
  blocks: ProjectedScheduleBlock[];
}

export interface ProjectedScheduleResult {
  active_break: ScheduleBreakInput | null;
  breaks: ScheduleBreakInput[];
  tracks: ProjectedScheduleTrack[];
}

export interface ProjectScheduleOptions {
  festivalStartDate?: string | null;
  timeZone?: string;
}

const MINUTE_MS = 60_000;
const DEFAULT_TIME_ZONE = "Asia/Kolkata";

function parseMs(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const ms = Date.parse(iso);
  return Number.isFinite(ms) ? ms : null;
}

function toIso(ms: number | null): string | null {
  if (ms === null || !Number.isFinite(ms)) return null;
  return new Date(ms).toISOString();
}

function getTimeZoneOffsetMs(utcMs: number, timeZone: string): number {
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });
  const parts = formatter.formatToParts(new Date(utcMs));
  const map: Record<string, number> = {};
  for (const part of parts) {
    if (part.type !== "literal") {
      map[part.type] = Number(part.value);
    }
  }
  const asUtcMs = Date.UTC(
    map.year ?? 1970,
    (map.month ?? 1) - 1,
    map.day ?? 1,
    map.hour ?? 0,
    map.minute ?? 0,
    map.second ?? 0,
  );
  return asUtcMs - utcMs;
}

function parsePlannedStartMs(
  track: ScheduleTrackInput,
  options?: ProjectScheduleOptions,
): number | null {
  const raw = track.planned_start_time?.trim();
  if (!raw) return null;

  // Full ISO datetime string can be parsed directly.
  if (raw.includes("T") || raw.includes("-")) {
    return parseMs(raw);
  }

  const startDate = options?.festivalStartDate?.trim();
  if (!startDate) return null;
  const dateMatch = /^(\d{4})-(\d{2})-(\d{2})/.exec(startDate);
  const timeMatch = /^(\d{1,2}):(\d{2})(?::(\d{2}))?/.exec(raw);
  if (!dateMatch || !timeMatch) return null;

  const baseYear = Number(dateMatch[1]);
  const baseMonth = Number(dateMatch[2]);
  const baseDay = Number(dateMatch[3]);
  const hour = Number(timeMatch[1]);
  const minute = Number(timeMatch[2]);
  const second = Number(timeMatch[3] ?? "0");
  const dayOffset = Math.max(track.day_number - 1, 0);

  const wallUtcGuess = Date.UTC(baseYear, baseMonth - 1, baseDay + dayOffset, hour, minute, second);
  if (!Number.isFinite(wallUtcGuess)) return null;

  const timeZone = options?.timeZone || DEFAULT_TIME_ZONE;
  try {
    const offset1 = getTimeZoneOffsetMs(wallUtcGuess, timeZone);
    const candidate = wallUtcGuess - offset1;
    const offset2 = getTimeZoneOffsetMs(candidate, timeZone);
    return wallUtcGuess - offset2;
  } catch {
    return wallUtcGuess;
  }
}

function applyBreakToCursor(
  cursorMs: number | null,
  brk: ScheduleBreakInput,
  nowMs: number,
): number | null {
  if (brk.state === "ACTIVE") {
    const startedMs = parseMs(brk.actual_started_at) ?? nowMs;
    const breakEndMs = Math.max(nowMs, startedMs + brk.planned_duration_minutes * MINUTE_MS);
    return cursorMs === null || cursorMs < breakEndMs ? breakEndMs : cursorMs;
  }
  if (brk.state === "RESUMED") {
    const resumedMs = parseMs(brk.actual_resumed_at);
    if (resumedMs !== null) {
      return cursorMs === null || cursorMs < resumedMs ? resumedMs : cursorMs;
    }
    return cursorMs;
  }
  if (cursorMs !== null && brk.state === "PLANNED") {
    return cursorMs + brk.planned_duration_minutes * MINUTE_MS;
  }
  return cursorMs;
}

export function projectScheduleClient(
  tracks: ReadonlyArray<ScheduleTrackInput>,
  breaks: ReadonlyArray<ScheduleBreakInput>,
  nowIso?: string,
  options?: ProjectScheduleOptions,
): ProjectedScheduleResult {
  const nowMs = parseMs(nowIso) ?? Date.now();
  const sortedBreaks = [...breaks].sort(
    (a, b) => a.day_number - b.day_number || (a.display_order ?? 0) - (b.display_order ?? 0),
  );
  const breakById = new Map<string, ScheduleBreakInput>();
  const activeBreakByDay = new Map<number, ScheduleBreakInput>();
  const resumedBreakByDay = new Map<number, ScheduleBreakInput>();
  const resumedBreakMsByDay = new Map<number, number>();
  let activeBreak: ScheduleBreakInput | null = null;

  for (const brk of sortedBreaks) {
    breakById.set(brk.id, brk);
    if (brk.state === "ACTIVE") {
      if (!activeBreak) activeBreak = brk;
      if (!activeBreakByDay.has(brk.day_number)) {
        activeBreakByDay.set(brk.day_number, brk);
      }
    }
    if (brk.state === "RESUMED") {
      const resumedMs = parseMs(brk.actual_resumed_at);
      if (resumedMs !== null) {
        const prevMs = resumedBreakMsByDay.get(brk.day_number);
        if (prevMs === undefined || resumedMs > prevMs) {
          resumedBreakByDay.set(brk.day_number, brk);
          resumedBreakMsByDay.set(brk.day_number, resumedMs);
        }
      }
    }
  }

  const sortedTracks = [...tracks].sort(
    (a, b) =>
      a.day_number - b.day_number ||
      (a.display_order ?? 0) - (b.display_order ?? 0) ||
      a.title.localeCompare(b.title),
  );

  const projectedTracks: ProjectedScheduleTrack[] = sortedTracks.map((track) => {
    const sortedBlocks = [...track.blocks].sort((a, b) => a.order_index - b.order_index);
    const hasExplicitBreakTag = sortedBlocks.some((b) => Boolean(b.after_break_id));
    const offsetMs = (track.active_offset_minutes ?? 0) * MINUTE_MS;
    const dayActiveBreak = activeBreakByDay.get(track.day_number) ?? null;
    const dayResumedBreak = resumedBreakByDay.get(track.day_number) ?? null;

    let cursorMs: number | null =
      parseMs(track.anchor_started_at) ?? parsePlannedStartMs(track, options);
    let offsetApplied = false;
    const appliedBreakIds = new Set<string>();
    let dayBreakApplied = false;

    const projectedBlocks: ProjectedScheduleBlock[] = sortedBlocks.map((block) => {
      const durMs = Math.max(1, block.duration_minutes || track.default_item_minutes || 15) * MINUTE_MS;

      if (block.state === "SKIPPED") {
        return {
          ...block,
          projected_start_at: toIso(parseMs(block.actual_started_at)),
          projected_end_at: toIso(parseMs(block.actual_ended_at)),
        };
      }

      if (block.state === "COMPLETED") {
        const startMs = parseMs(block.actual_started_at) ?? cursorMs;
        const actualEndMs = parseMs(block.actual_ended_at);
        const endMs = actualEndMs ?? (startMs !== null ? startMs + durMs : null);
        if (endMs !== null) {
          cursorMs = endMs;
        }
        return {
          ...block,
          projected_start_at: toIso(startMs),
          projected_end_at: toIso(endMs),
        };
      }

      if (block.after_break_id && !appliedBreakIds.has(block.after_break_id)) {
        const brk = breakById.get(block.after_break_id);
        if (brk) {
          cursorMs = applyBreakToCursor(cursorMs, brk, nowMs);
        }
        appliedBreakIds.add(block.after_break_id);
      }

      // Mirror T057: apply fallback day break only to QUEUED blocks on started tracks.
      if (
        block.state === "QUEUED" &&
        cursorMs !== null &&
        !hasExplicitBreakTag &&
        !dayBreakApplied
      ) {
        if (dayActiveBreak) {
          cursorMs = applyBreakToCursor(cursorMs, dayActiveBreak, nowMs);
          dayBreakApplied = true;
        } else if (dayResumedBreak) {
          cursorMs = applyBreakToCursor(cursorMs, dayResumedBreak, nowMs);
          dayBreakApplied = true;
        }
      }

      if (block.state === "IN_PROGRESS") {
        let startMs = parseMs(block.actual_started_at);
        if (startMs === null && cursorMs !== null) {
          if (!offsetApplied) {
            cursorMs += offsetMs;
            offsetApplied = true;
          }
          startMs = cursorMs;
        }
        const endMs = startMs !== null ? startMs + durMs : null;
        if (endMs !== null) {
          cursorMs = endMs;
        }
        return {
          ...block,
          projected_start_at: toIso(startMs),
          projected_end_at: toIso(endMs),
        };
      }

      // QUEUED
      let startMs: number | null = null;
      let endMs: number | null = null;
      if (cursorMs !== null) {
        if (!offsetApplied) {
          cursorMs += offsetMs;
          offsetApplied = true;
        }
        startMs = cursorMs;
        endMs = cursorMs + durMs;
        cursorMs = endMs;
      }
      return {
        ...block,
        projected_start_at: toIso(startMs),
        projected_end_at: toIso(endMs),
      };
    });

    return {
      ...track,
      blocks: projectedBlocks,
    };
  });

  return {
    active_break: activeBreak,
    breaks: sortedBreaks,
    tracks: projectedTracks,
  };
}

export function formatScheduleClock(iso: string | null | undefined, locale = "en"): string {
  const ms = parseMs(iso);
  if (ms === null) return "";
  try {
    return new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
      hour: "numeric",
      minute: "2-digit",
    }).format(new Date(ms));
  } catch {
    return new Date(ms).toISOString().slice(11, 16);
  }
}
