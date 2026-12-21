/** Spec 011: the samaj's library — activities, groups (divisions) and event types. Data, not code. */

import type { ActivityType } from "@moc-community/api-client";

export type { ActivityType };

export interface Division {
  id: string;
  slug: string;
  name: string;
  name_hi: string;
  age_min: number | null;
  age_max: number | null;
  gender: "" | "MALE" | "FEMALE";
  active: boolean;
  display_order: number;
  uses: number;
}

export interface EventTypeItem {
  id: string;
  slug: string;
  name: string;
  name_hi: string;
  icon: string;
  active: boolean;
  display_order: number;
  uses: number;
}

export type CategoryModuleDimension = "FORMAT" | "GROUP" | "AGE_TIER";

export interface CategoryModuleItem {
  id: string;
  dimension: CategoryModuleDimension;
  slug: string;
  name: string;
  name_hi: string;
  entry_type: "" | "SOLO" | "DOUBLES" | "TEAM" | "GROUP";
  gender: "" | "MALE" | "FEMALE";
  age_min: number | null;
  age_max: number | null;
  is_default_neutral: boolean;
  youth_name?: string;
  youth_name_hi?: string;
  doubles_name?: string;
  doubles_name_hi?: string;
  active: boolean;
  display_order: number;
  uses: number;
}

export type LibraryItem = ActivityType | Division | EventTypeItem | CategoryModuleItem;

/** Result styles stay in code; each has its own scoring screen. Labels live in the messages. */
export const RESULT_STYLES = [
  "SETS_POINTS",
  "WIN_DRAW_LOSS",
  "CRICKET_INNINGS",
  "GENERIC_SCORE",
  "JUDGE_RUBRIC",
  "PARTICIPATION",
] as const;
export type ResultStyle = (typeof RESULT_STYLES)[number];

/** Styles decided by a match between two sides: these can be casual games. */
export const MATCH_STYLES: readonly string[] = ["SETS_POINTS", "WIN_DRAW_LOSS", "CRICKET_INNINGS", "GENERIC_SCORE"];

export const ENTRY_KINDS = ["SOLO", "DOUBLES", "TEAM"] as const;

/** Which kind of activity a result style usually is. */
export function kindFor(style: string): "GAME" | "CULTURAL" | "OTHER" {
  if (style === "JUDGE_RUBRIC") return "CULTURAL";
  if (style === "PARTICIPATION") return "OTHER";
  return "GAME";
}

/** The casual game form offers active activities with a match result style, in library order. */
export function casualGames<T extends Pick<ActivityType, "active" | "template_type" | "display_order">>(
  list: T[],
): T[] {
  return list
    .filter((a) => a.active !== false && MATCH_STYLES.includes(String(a.template_type)))
    .sort((a, b) => (a.display_order ?? 0) - (b.display_order ?? 0));
}

/** Same name allowed only with another result style (spec edge case). */
export function nameClash(
  list: Pick<ActivityType, "id" | "name" | "template_type">[],
  name: string,
  style: string,
  ownId?: string,
): boolean {
  const n = name.trim().toLowerCase();
  return list.some(
    (a) => a.id !== ownId && (a.name ?? "").trim().toLowerCase() === n && a.template_type === style,
  );
}

/** Who a group is for, as message parts: { age: "upTo" | "from" | "between" | "any", ... }. */
export function divisionRule(d: Pick<Division, "age_min" | "age_max" | "gender">): {
  age: "any" | "upTo" | "from" | "between";
  min: number | null;
  max: number | null;
  gender: "" | "MALE" | "FEMALE";
} {
  const min = d.age_min ?? null;
  const max = d.age_max ?? null;
  const age = min == null && max == null ? "any" : min == null ? "upTo" : max == null ? "from" : "between";
  return { age, min, max, gender: d.gender ?? "" };
}

const CASUAL_CACHE = "moc.casualGames.v1";

/** Keep the last list so the casual form works offline. */
export function saveCasualList(list: ActivityType[], store: Pick<Storage, "setItem"> | null = safeStorage()) {
  try {
    store?.setItem(CASUAL_CACHE, JSON.stringify(list));
  } catch {
    /* storage full or blocked: the form still works online */
  }
}

export function readCasualList(store: Pick<Storage, "getItem"> | null = safeStorage()): ActivityType[] {
  try {
    const raw = store?.getItem(CASUAL_CACHE);
    const list = raw ? JSON.parse(raw) : [];
    return Array.isArray(list) ? list : [];
  } catch {
    return [];
  }
}

function safeStorage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}
