/**
 * Spec 075: the board of what is on now. A game keeps its place while the page is open, so that nobody has
 * to look for it again. Pure: tested in plain Node.
 */
import type { LiveItem } from "@moc-community/api-client";

import { scoreView } from "../score-view.ts";
import { eventDay } from "./dates.ts";

/** So many rows are open. The others come in place with a tap. */
export const BOARD_ROWS = 7;
/** So long a finished game keeps its place before another one may take it. */
const REST_MS = 2 * 60_000;

export interface Slot {
  key: string;
  item: LiveItem;
  /** When this page saw that it is over; 0 while it is on. */
  over: number;
}
type Mine = (item: LiveItem) => boolean;

/** Those who perform one after the other in a programme share its row. */
function byKey(items: readonly LiveItem[]): Map<string, LiveItem> {
  const found = new Map<string, LiveItem>();
  for (const item of items) {
    const key = item.kind === "match" ? item.id : `stage-${item.category_id}`;
    found.set(found.has(key) ? item.id : key, item);
  }
  return found;
}

const slotsOf = (items: readonly LiveItem[]): Slot[] => [...byKey(items)].map(([key, item]) => ({ key, item, over: 0 }));

/** The same answer for the page of one game: what is on, what is just over, and what comes next in it today. */
export function ofGame<F extends { live?: readonly LiveItem[]; just_finished?: readonly LiveItem[]; up_next?: readonly LiveItem[] }>(
  feed: F,
  game: string,
  now: Date = new Date(),
): F {
  const here = (items: readonly LiveItem[] = []) => items.filter((i) => i.module_slug === game);
  const today = (i: LiveItem) => Boolean(i.scheduled_at) && eventDay(new Date(i.scheduled_at ?? "")) === eventDay(now);
  return { ...feed, live: here(feed.live), just_finished: here(feed.just_finished), up_next: here(feed.up_next).filter(today) };
}

/** Own and followed games, then those with a score, then the others, then the stage. */
function weight(item: LiveItem, mine: Mine): number {
  if (mine(item)) return 0;
  if (item.kind !== "match") return 3;
  return scoreView(item.score_payload) ? 1 : 2;
}

const place = (item: LiveItem) => `${item.module_name} ${item.place}`;

export function firstBoard(live: readonly LiveItem[], mine: Mine): Slot[] {
  return slotsOf(live).sort(
    (a, b) => weight(a.item, mine) - weight(b.item, mine) || place(a.item).localeCompare(place(b.item), "en", { numeric: true }),
  );
}

/** Once it is known whose games are followed here, they go to the top. The others keep their order. */
export function mineFirst(slots: readonly Slot[], mine: Mine): Slot[] {
  return [...slots.filter((s) => mine(s.item)), ...slots.filter((s) => !mine(s.item))];
}

/** Without what is over: only when somebody asks for the newest or comes back after a while. */
export const withoutOver = (slots: readonly Slot[]): Slot[] => slots.filter((s) => !s.over);

/**
 * The same board with what the server says now. What is over stays as "Finished" with its last score. A new
 * game takes the place of one that has been over for a while, else it goes to the end; an own game to the top.
 */
export function nextBoard(slots: readonly Slot[], live: readonly LiveItem[], finished: readonly LiveItem[], mine: Mine, now: number): Slot[] {
  if (!slots.length) return firstBoard(live, mine);
  const on = byKey(live);
  const done = byKey(finished);
  const next: Slot[] = [];
  for (const slot of slots) {
    const item = on.get(slot.key);
    const end = done.get(slot.key);
    if (item) next.push({ key: slot.key, item, over: 0 });
    else if (end) next.push({ key: slot.key, item: end, over: slot.over || now });
    else if (slot.over) next.push(slot);
    // Else it was put back to "not started", or the stage is empty: nothing says that it is finished.
    on.delete(slot.key);
  }
  for (const slot of firstBoard([...on.values()], mine)) {
    const first = next.findIndex((s) => !mine(s.item));
    const free = next.findIndex((s) => s.over > 0 && now - s.over >= REST_MS);
    if (mine(slot.item)) next.splice(first < 0 ? next.length : first, 0, slot);
    else if (free >= 0) next[free] = slot;
    else next.push(slot);
  }
  return next;
}

/** The words over the numbers. */
export type Head = { word: "sets" | "over" } | { word: "setN"; n: number } | { word: "overs"; overs: string };
export interface Cell {
  text: string;
  /** These numbers are changing now. */
  now: boolean;
}
export interface ScoreRow {
  heads: (Head | null)[];
  /** One list of numbers for each side. Null: this side has not batted yet. */
  sides: [(Cell | null)[], (Cell | null)[]];
}

/** Who bats now: the ball by ball score says it, else it is the innings that came last. */
function battingSide(payload: unknown): string {
  const p = (payload ?? {}) as { live?: { batting_side?: unknown }; innings?: { side?: unknown; runs?: unknown; overs?: unknown }[] };
  const told = p.live?.batting_side;
  if (told === "A" || told === "B") return told;
  const begun = (p.innings ?? []).filter((i) => Number(i?.runs) || Number(i?.overs));
  return String(begun[begun.length - 1]?.side ?? "");
}

/** The score as columns: sets and points, runs, or points. Null for a game without points. */
export function scoreRow(payload: unknown, over = false): ScoreRow | null {
  const score = scoreView(payload);
  if (!score) return null;
  const end: Head = { word: "over" };
  const both = <T>(of: (i: 0 | 1) => T): [T, T] => [of(0), of(1)];
  if (score.kind === "sets") {
    const won = (i: 0 | 1): Cell => ({ text: String(score.won[i]), now: false });
    if (over) return { heads: [end], sides: both((i) => [won(i)]) };
    const points = (i: 0 | 1): Cell => ({ text: String(score.points[i]), now: score.playing });
    const set: Head = { word: "setN", n: score.set };
    return score.won[0] || score.won[1]
      ? { heads: [{ word: "sets" }, set], sides: both((i) => [won(i), points(i)]) }
      : { heads: [set], sides: both((i) => [points(i)]) };
  }
  if (score.kind === "innings") {
    const bats = battingSide(payload) === "B" ? 1 : 0;
    const card = score.sides[bats] ?? score.sides[1 - bats];
    const cell = (i: 0 | 1): Cell | null => {
      const side = score.sides[i];
      return side && { text: `${side.runs}/${side.wickets}`, now: !over && i === bats };
    };
    return { heads: [over ? end : { word: "overs", overs: card?.overs ?? "" }], sides: both((i) => [cell(i)]) };
  }
  return { heads: [over ? end : null], sides: both((i) => [{ text: String(score.points[i]), now: !over }]) };
}
