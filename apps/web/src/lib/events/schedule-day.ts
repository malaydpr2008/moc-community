/** The schedule as people read it (spec 038, story 3): by time, whatever the court. */
import { pick, pickField } from "../pick.ts";
import type { ProjectedScheduleTrack, ScheduleBlockState } from "./schedule";

export interface DayItem {
  id: string;
  day: number;
  start: string | null;
  state: ScheduleBlockState;
  /** The game, or the item's own title when it belongs to none. */
  title: string;
  /** Who plays, the group, or what else the organizer wrote. */
  detail: string;
  place: string;
  moduleSlug: string;
  categoryId: string | null;
  matchId: string | null;
  /** The match itself already runs or is over, even if its row in the schedule does not say so yet. */
  begun: boolean;
  /** The entries of the match, when it is one. */
  entryIds: string[];
}

export interface ScheduleLookup {
  modules: readonly { id: string; name?: string; name_hi?: string; slug?: string }[];
  categories: readonly { id: string; module_id: string; name?: string; name_hi?: string }[];
  matches: readonly {
    id: string;
    side_a_name?: string;
    side_b_name?: string;
    side_a_registration_id?: string | null;
    side_b_registration_id?: string | null;
    status?: string;
  }[];
}

const same = (a: string, b: string) => a.trim().toLocaleLowerCase() === b.trim().toLocaleLowerCase();

export function dayItems(
  locale: string,
  tracks: readonly ProjectedScheduleTrack[],
  lookup: ScheduleLookup,
): DayItem[] {
  const modules = new Map(lookup.modules.map((m) => [m.id, m]));
  const categories = new Map(lookup.categories.map((c) => [c.id, c]));
  const matches = new Map(lookup.matches.map((m) => [m.id, m]));
  return tracks.flatMap((track) => {
    const place = pick(locale, track.title, track.title_hi);
    return track.blocks.map((block) => {
      const category = block.category_id ? categories.get(block.category_id) : undefined;
      const game = modules.get(category?.module_id ?? track.activity_module_id ?? "");
      const match = block.match_id ? matches.get(block.match_id) : undefined;
      const own = pick(locale, block.title, block.title_hi);
      const gameName = pickField(locale, game, "name");
      const title = gameName || own || place;
      const sides = match ? [match.side_a_name, match.side_b_name].filter(Boolean).join(" – ") : "";
      const details = [
        pickField(locale, category, "name"),
        sides,
        // The organizer's own words, unless the match or the group says it already.
        own && !sides && !same(own, title) && !(gameName && category && own.includes(pickField(locale, category, "name")))
          ? own
          : "",
      ];
      return {
        id: block.id,
        day: track.day_number,
        start: block.projected_start_at,
        state: block.state,
        title,
        detail: details.filter(Boolean).join(", "),
        place: same(place, title) ? "" : place,
        moduleSlug: game?.slug ?? "",
        categoryId: block.category_id ?? null,
        matchId: match?.id ?? null,
        begun: Boolean(match?.status) && match?.status !== "SCHEDULED",
        entryIds: [match?.side_a_registration_id, match?.side_b_registration_id].filter((x): x is string => Boolean(x)),
      };
    });
  });
}

/** Items that start at the same minute are one row of the page; those without a time come last. */
export function groupByTime(items: readonly DayItem[]): { start: string | null; items: DayItem[] }[] {
  const groups = new Map<string, DayItem[]>();
  for (const item of items) {
    const key = item.start ? item.start.slice(0, 16) : "";
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return [...groups]
    .sort(([a], [b]) => (a === "" ? 1 : b === "" ? -1 : a.localeCompare(b)))
    .map(([, found]) => ({ start: found[0]?.start ?? null, items: found }));
}

export interface PlayedEntry {
  registrationId: string;
  categoryId: string;
}

/** What an entry plays: its own matches, and items for its whole group. */
export function itemsOfEntries(items: readonly DayItem[], entries: readonly PlayedEntry[]): DayItem[] {
  const own = new Set(entries.map((e) => e.registrationId));
  const groups = new Set(entries.map((e) => e.categoryId));
  return items.filter((i) =>
    i.entryIds.length ? i.entryIds.some((id) => own.has(id)) : i.categoryId !== null && groups.has(i.categoryId),
  );
}

/** A match that did not begin yet: only then "tell me when it goes live" makes sense. */
export const canWaitFor = (i: DayItem): i is DayItem & { matchId: string } => 
  i.matchId !== null && i.state === "QUEUED" && !i.begun;

export const isOver = (i: DayItem) => i.state === "COMPLETED" || i.state === "SKIPPED";

/** The date of day N of the event. */
export function dateOfDay(startDate: string, day: number): string {
  const [y, m, d] = startDate.split("-").map(Number);
  return new Date(Date.UTC(y ?? 1970, (m ?? 1) - 1, (d ?? 1) + day - 1)).toISOString().slice(0, 10);
}

/** The day to open first: today while the event runs, else its first day. */
export function firstDay(days: readonly number[], startDate: string | null | undefined, today: string): number {
  const now = startDate ? days.find((d) => dateOfDay(startDate, d) === today) : undefined;
  return now ?? days[0] ?? 1;
}
