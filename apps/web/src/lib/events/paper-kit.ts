/**
 * Spec 032 (FR-030): sizes and order of the papers for running the event with pen and paper.
 * Pure: tested in plain Node (paper-kit.test.ts).
 */
import { defaultLastPoints } from "../rally.ts";

function whole(value: unknown, fallback: number, low: number, high: number): number {
  const n = Math.trunc(Number(value ?? NaN));
  return Number.isFinite(n) && n >= low && n <= high ? n : fallback;
}

export function pages<T>(rows: readonly T[], perPage: number): T[][] {
  const out: T[][] = [];
  for (let i = 0; i < rows.length; i += perPage) out.push(rows.slice(i, i + perPage));
  return out;
}

export interface SetSheet {
  /** Points needed in each set, in order; the deciding set can be shorter. */
  sets: number[];
  players: number;
  unit: string;
}

/** A sheet for a game played in sets, from the game's settings. */
export function setSheet(config: Record<string, unknown> | null | undefined, playing?: number | null): SetSheet {
  const bestOf = whole(config?.best_of, 3, 1, 9);
  const points = whole(config?.points_to_win, 25, 1, 200);
  const last = whole(config?.last_set_points, defaultLastPoints(points), 1, 200);
  return {
    sets: Array.from({ length: bestOf }, (_, i) => (bestOf > 1 && i === bestOf - 1 ? last : points)),
    players: whole(playing ?? config?.players_per_team, 6, 1, 15),
    unit: String(config?.unit_label ?? "").trim() || "Set",
  };
}

/** Boxes to cross out for one side in one set: the target and some more for a two-point lead. */
export function pointBoxes(points: number): { boxes: number; columns: number } {
  const boxes = Math.ceil((points + 5) / 10) * 10;
  return { boxes, columns: boxes === 30 ? 15 : Math.min(20, boxes) };
}

/** Lines on a team sheet: everyone in the team, then blank lines up to the biggest squad. */
export function teamLines(players: number, squadMax?: number | null, playing?: number | null): number {
  return Math.max(players, squadMax ?? (playing ? playing + 4 : 12));
}

export interface ScheduleRowLike {
  starts_at: string | null;
  place: string;
}

export interface ScheduleDay<R> {
  /** `YYYY-MM-DD` in the event's time zone; empty for lines without a time yet. */
  day: string;
  places: { place: string; rows: R[] }[];
}

/** By day, then ground, then time. Lines without a time come last. */
export function scheduleDays<R extends ScheduleRowLike>(rows: readonly R[], timeZone = "Asia/Kolkata"): ScheduleDay<R>[] {
  const dayOf = new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" });
  const days = new Map<string, Map<string, R[]>>();
  const timed = rows.filter((r) => r.starts_at);
  timed.sort((a, b) => Date.parse(a.starts_at!) - Date.parse(b.starts_at!));
  for (const row of [...timed, ...rows.filter((r) => !r.starts_at)]) {
    const day = row.starts_at ? dayOf.format(new Date(row.starts_at)) : "";
    const places = days.get(day) ?? new Map<string, R[]>();
    days.set(day, places);
    const place = row.place.trim();
    places.set(place, [...(places.get(place) ?? []), row]);
  }
  return [...days].map(([day, places]) => ({
    day,
    places: [...places]
      .map(([place, list]) => ({ place, rows: list }))
      .sort((a, b) => Number(!a.place) - Number(!b.place) || a.place.localeCompare(b.place, "en", { numeric: true })),
  }));
}

/** Games and groups people can still choose on the paper sign-up form. */
export function formGames<M extends { categories: readonly { registration_open?: boolean }[] }>(
  modules: readonly M[],
): { game: M; groups: M["categories"][number][] }[] {
  return modules
    .map((game) => ({
      game,
      groups: [...game.categories].filter((c) => c.registration_open !== false) as M["categories"][number][],
    }))
    .filter((g) => g.groups.length > 0);
}
