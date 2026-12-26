/**
 * Spec 075: a site admin decides when visitors see the coverage: by itself on event days, at once, or not at all.
 * Pure: tested in plain Node.
 */
import type { FestivalList, SiteSettings } from "@moc-community/api-client";

import { dayAfter } from "./dates.ts";
import type { HomePlan } from "./event-home.ts";

export type CoverageChoice = "auto" | "show" | "hide";
export const CHOICES: readonly CoverageChoice[] = ["auto", "show", "hide"];

/** Two fields of the site settings. A page of an older version knows only the first one. */
type Fields = Required<Pick<SiteSettings, "coverage_front_page" | "coverage_always">>;

const FIELDS: Record<CoverageChoice, Fields> = {
  auto: { coverage_front_page: true, coverage_always: false },
  show: { coverage_front_page: true, coverage_always: true },
  hide: { coverage_front_page: false, coverage_always: false },
};

export const fieldsOf = (choice: CoverageChoice): Fields => FIELDS[choice];

export const choiceOf = (site: Partial<Fields>): CoverageChoice =>
  site.coverage_front_page === false ? "hide" : site.coverage_always ? "show" : "auto";

type Phase = HomePlan["phase"];

/** The front page is the coverage. */
export const isFront = (choice: CoverageChoice, phase: Phase): boolean =>
  choice === "show" || (choice === "auto" && phase === "during");

/** The event goes on below a match, a photo, winners or news. By itself it does so after the event too. */
export const goesOn = (choice: CoverageChoice, phase: Phase): boolean =>
  choice === "show" || (choice === "auto" && phase !== "before");

export interface Outlook {
  /** What visitors see on the front page now. */
  sees: "coverage" | "old" | "noEvent";
  /** What comes by itself, and on which day at 4 in the morning. */
  next: "comes" | "goes" | "stays" | "undated" | "later" | "waits";
  day: string;
}

/** `event`: the one on the front page, as the server sees it now. The clock of the phone does not count. */
export function outlookOf(
  choice: CoverageChoice,
  event: Pick<FestivalList, "phase" | "start_date" | "end_date"> | null,
): Outlook {
  if (!event) return { sees: "noEvent", next: "waits", day: "" };
  const phase = event.phase === "during" || event.phase === "after" ? event.phase : "before";
  const sees = isFront(choice, phase) ? "coverage" : "old";
  const first = event.start_date ?? "";
  if (choice !== "auto") return { sees, next: "stays", day: "" };
  if (phase === "after") return { sees, next: "later", day: "" };
  if (!first) return { sees, next: "undated", day: "" };
  if (phase === "before") return { sees, next: "comes", day: first };
  return { sees, next: "goes", day: dayAfter(event.end_date || first) };
}
