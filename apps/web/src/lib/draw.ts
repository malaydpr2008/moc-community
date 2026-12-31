/** Spec 012: pure helpers for the draw editor (slots are entry ids, "BYE" or null). */
import { pickField } from "./pick.ts";

export const BYE = "BYE";
export type Slot = string | null;

/** First-round pairs for a knockout: [[slot 0, slot 1], [slot 2, slot 3], ...]. */
export function pairs(slots: Slot[]): Array<[number, number]> {
  const out: Array<[number, number]> = [];
  for (let i = 0; i + 1 < slots.length; i += 2) out.push([i, i + 1]);
  return out;
}

/** Put an entry (or BYE) in a slot; the entry leaves any other slot it was in. */
export function place(slots: Slot[], index: number, value: string): Slot[] {
  const next = slots.map((s) => (value !== BYE && s === value ? null : s));
  next[index] = value;
  return next;
}

export function clearSlot(slots: Slot[], index: number): Slot[] {
  const next = [...slots];
  next[index] = null;
  return next;
}

export function swap(slots: Slot[], a: number, b: number): Slot[] {
  const next = [...slots];
  [next[a], next[b]] = [next[b], next[a]];
  return next;
}

/** Entries not in any slot, in the given order. */
export function unplaced<T extends { id: string }>(
  entries: T[],
  slots: Slot[],
): T[] {
  const placed = new Set(
    slots.filter((s): s is string => Boolean(s) && s !== BYE),
  );
  return entries.filter((e) => !placed.has(e.id));
}

/** What to say before the lock: empty slots stop it, matches of two BYEs (by number) only get a note. */
export function lockProblems(
  slots: Slot[],
  knockout: boolean,
): { empty: number; twoByes: number[] } {
  const empty = slots.filter((s) => !s).length;
  const twoByes = knockout
    ? pairs(slots)
        .map(([a, b], i) => (slots[a] === BYE && slots[b] === BYE ? i + 1 : 0))
        .filter(Boolean)
    : [];
  return { empty, twoByes };
}

/** Slots newly filled between two versions, in the order the server drew them. */
export function revealOrder(
  before: Slot[],
  after: Slot[],
  order: string[],
): number[] {
  const fresh = new Set(
    after.map((s, i) => (s && s !== before[i] ? i : -1)).filter((i) => i >= 0),
  );
  const byEntry = order
    .map((id) => after.indexOf(id))
    .filter((i) => fresh.has(i));
  const rest = [...fresh].filter((i) => !byEntry.includes(i));
  return [...byEntry, ...rest];
}

export const GROUP_LETTERS = "ABCDEFGHIJKLMNOP";

/** Groups-then-knockout: the slots split into groups of `size`, lettered A, B, ... */
export function groupChunks(
  slots: Slot[],
  size: number,
): Array<{ letter: string; indexes: number[] }> {
  if (size <= 0) return [];
  const out: Array<{ letter: string; indexes: number[] }> = [];
  for (let start = 0; start < slots.length; start += size) {
    const indexes: number[] = [];
    for (let i = start; i < Math.min(start + size, slots.length); i++)
      indexes.push(i);
    out.push({ letter: GROUP_LETTERS[out.length] ?? "?", indexes });
  }
  return out;
}

/** Groups with fewer than `least` players: these stop the lock. */
export function smallGroups(
  slots: Slot[],
  size: number,
  least: number,
): string[] {
  return groupChunks(slots, size)
    .filter(
      (g) =>
        g.indexes.filter((i) => slots[i] && slots[i] !== BYE).length < least,
    )
    .map((g) => g.letter);
}

const PLACE_EN = ["1st", "2nd", "3rd", "4th", "5th", "6th", "7th", "8th"];
const PLACE_HI = ["पहला", "दूसरा", "तीसरा", "चौथा", "पाँचवाँ", "छठा", "सातवाँ", "आठवाँ"];

/**
 * A groups knockout keeps codes like "A1" (Group A, 1st place) for its first
 * round until the groups finish. Show them as words; any other name is kept.
 */
/** A knockout match needs a winner; a match in a group may end level. As `needs_winner` on the server. */
export function cannotEndLevel(match: { category_format?: string; stage?: string }): boolean {
  return match.category_format === "KNOCKOUT" || (match.category_format === "GROUPS_KNOCKOUT" && match.stage !== "GROUP");
}

export function sideName(name: string | null | undefined, locale: string): string {
  const m = /^([A-P])([1-8])$/.exec(name ?? "");
  if (!m) return name ?? "";
  const i = Number(m[2]) - 1;
  return locale === "hi"
    ? `समूह ${m[1]} · ${PLACE_HI[i]} स्थान`
    : `Group ${m[1]} · ${PLACE_EN[i]} place`;
}

interface Sides {
  side_a_name?: string | null;
  side_b_name?: string | null;
}

/** A side of a match in the language of the reader. Empty while nobody is known. */
export function sideIn(locale: string, match: Sides, side: "a" | "b"): string {
  const name = pickField(locale, match, `side_${side}_name`);
  return name === "TBD" ? "" : sideName(name, locale);
}
