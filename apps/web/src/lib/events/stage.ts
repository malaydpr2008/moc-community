import type { StageEntry, StageProgramme } from "@moc-community/api-client";

import { hasWords, searchText, wordsOf } from "../find-words.ts";

/** Spec 062: the scorer of a stage programme marks who is on stage. There is no order and no "next". */

export interface StageLists {
  live: StageEntry | null;
  waiting: StageEntry[];
  done: StageEntry[];
}

/** Who is on stage, and the others that fit the words somebody typed. */
export function stageLists(entries: readonly StageEntry[], text = ""): StageLists {
  const words = wordsOf(text);
  const fits = (e: StageEntry) =>
    !words.length || hasWords(searchText([e.name, e.name_hi, e.village_unit, e.village_unit_hi, e.title]), words);
  return {
    live: entries.find((e) => e.state === "LIVE") ?? null,
    waiting: entries.filter((e) => e.state === "WAITING" && fits(e)),
    done: entries.filter((e) => e.state === "DONE" && fits(e)),
  };
}

const REFUSED = ["not_yet", "event_over", "not_your_match", "programme_over", "entry_gone"];

/** Which sentence says why a tap was not saved. */
export function stageProblem(status: number, code: unknown): string {
  if (status === 0) return "offline";
  if (REFUSED.includes(String(code))) return String(code);
  return status === 401 || status === 403 ? "forbidden" : status === 404 ? "not_found" : "failed";
}

/** The same rule as `is_stage` on the server: a group that ends with three places is a race, whatever its game. */
export const isStageGroup = (template: string | undefined, format: string | undefined): boolean =>
  (template === "JUDGE_RUBRIC" || template === "PARTICIPATION") && format !== "DIRECT_PODIUM";

/** The page of a programme, for its scorer and the admins. */
export const stageHref = (slug: string, categoryId: string): string => `/work/events/${slug}/stage/${categoryId}`;

export type StageAction = "START" | "LIVE" | "DONE" | "BACK" | "OVER" | "REOPEN";
export type { StageProgramme };
