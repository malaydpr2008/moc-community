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

const MINUTE_MS = 60_000;

function parseMs(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const ms = Date.parse(iso);
  return Number.isFinite(ms) ? ms : null;
}

function toIso(ms: number | null): string | null {
  if (ms === null || !Number.isFinite(ms)) return null;
  return new Date(ms).toISOString();
}

export function projectScheduleClient(
  tracks: ReadonlyArray<ScheduleTrackInput>,
  breaks: ReadonlyArray<ScheduleBreakInput>,
  nowIso?: string,
): ProjectedScheduleResult {
  const nowMs = parseMs(nowIso) ?? Date.now();
  const sortedBreaks = [...breaks].sort(
    (a, b) => a.day_number - b.day_number || (a.display_order ?? 0) - (b.display_order ?? 0),
  );
  const breakById = new Map<string, ScheduleBreakInput>();
  const activeBreakByDay = new Map<number, ScheduleBreakInput>();
  let activeBreak: ScheduleBreakInput | null = null;

  for (const brk of sortedBreaks) {
    breakById.set(brk.id, brk);
    if (brk.state === "ACTIVE") {
      if (!activeBreak) activeBreak = brk;
      if (!activeBreakByDay.has(brk.day_number)) {
        activeBreakByDay.set(brk.day_number, brk);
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
    const offsetMs = (track.active_offset_minutes ?? 0) * MINUTE_MS;
    const anchorMs = parseMs(track.anchor_started_at);
    const dayActiveBreak = activeBreakByDay.get(track.day_number) ?? null;

    let cursorMs: number | null = anchorMs;
    let offsetApplied = false;
    const appliedBreakIds = new Set<string>();
    let pausedFallbackApplied = false;

    const projectedBlocks: ProjectedScheduleBlock[] = sortedBlocks.map((block) => {
      const durMs = Math.max(1, block.duration_minutes) * MINUTE_MS;

      if (block.state === "COMPLETED") {
        const startMs = parseMs(block.actual_started_at) ?? cursorMs;
        const endMs = parseMs(block.actual_ended_at) ?? (startMs !== null ? startMs + durMs : null);
        if (endMs !== null) {
          cursorMs = endMs;
        }
        return {
          ...block,
          projected_start_at: toIso(startMs),
          projected_end_at: toIso(endMs),
        };
      }

      if (block.state === "SKIPPED") {
        return {
          ...block,
          projected_start_at: toIso(cursorMs),
          projected_end_at: toIso(cursorMs),
        };
      }

      if (block.after_break_id) {
        const brk = breakById.get(block.after_break_id);
        if (brk && !appliedBreakIds.has(brk.id)) {
          appliedBreakIds.add(brk.id);
          if (brk.state === "RESUMED") {
            const resumedMs = parseMs(brk.actual_resumed_at);
            if (resumedMs !== null) {
              cursorMs = resumedMs;
            }
          } else if (brk.state === "ACTIVE") {
            const startedMs = parseMs(brk.actual_started_at);
            const expectedResumeMs =
              startedMs !== null
                ? Math.max(startedMs + brk.planned_duration_minutes * MINUTE_MS, nowMs)
                : nowMs + brk.planned_duration_minutes * MINUTE_MS;
            cursorMs = cursorMs !== null ? Math.max(cursorMs, expectedResumeMs) : expectedResumeMs;
          } else if (cursorMs !== null) {
            cursorMs += brk.planned_duration_minutes * MINUTE_MS;
          }
          pausedFallbackApplied = true;
        }
      } else if (
        block.state === "QUEUED" &&
        track.state === "PAUSED_BREAK" &&
        dayActiveBreak &&
        !pausedFallbackApplied &&
        appliedBreakIds.size === 0
      ) {
        const startedMs = parseMs(dayActiveBreak.actual_started_at);
        const expectedResumeMs =
          startedMs !== null
            ? Math.max(startedMs + dayActiveBreak.planned_duration_minutes * MINUTE_MS, nowMs)
            : nowMs + dayActiveBreak.planned_duration_minutes * MINUTE_MS;
        cursorMs = cursorMs !== null ? Math.max(cursorMs, expectedResumeMs) : expectedResumeMs;
        pausedFallbackApplied = true;
      }

      if (!offsetApplied && cursorMs !== null) {
        cursorMs += offsetMs;
        offsetApplied = true;
      }

      if (block.state === "IN_PROGRESS") {
        const startMs = parseMs(block.actual_started_at) ?? cursorMs;
        const endMs = startMs !== null ? Math.max(startMs + durMs, nowMs) : null;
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
      const startMs = cursorMs;
      const endMs = startMs !== null ? startMs + durMs : null;
      if (endMs !== null) {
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
