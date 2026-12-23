/** Spec 051: the rules of the Volunteer page and of the organizer's request list. */

export const TASKS = ["SCORER", "MEDIA", "PLACE", "STAGE", "HELP"] as const;
export type Task = (typeof TASKS)[number];

/** Permanent controls (spec 055), in the order they are shown. */
export const CONTROLS = ["JOURNALIST", "TRUSTED_WRITER", "MATCH_STARTER", "STAGE"] as const;
export type ControlName = (typeof CONTROLS)[number];
/** For people who did well: only a site admin gives and takes them. */
const ONLY_OWNER: readonly ControlName[] = ["TRUSTED_WRITER"];

/** What somebody needs for the tasks they asked for. Scoring and website help need no switch. */
export function controlsFor(tasks: readonly string[]): ControlName[] {
  const of: Record<string, ControlName> = { MEDIA: "JOURNALIST", PLACE: "MATCH_STARTER", STAGE: "STAGE" };
  return CONTROLS.filter((c) => tasks.some((x) => of[x] === c));
}

/** One switch moved: to post news at once somebody must be a journalist first. */
export function withControl(on: readonly ControlName[], control: ControlName, value: boolean): ControlName[] {
  const next = new Set(on);
  if (value) next.add(control);
  else next.delete(control);
  if (value && control === "TRUSTED_WRITER") next.add("JOURNALIST");
  if (!value && control === "JOURNALIST") next.delete("TRUSTED_WRITER");
  return CONTROLS.filter((c) => next.has(c));
}

export type SwitchState = "open" | "locked" | "hidden";

/** Which switches this admin sees, and which of them they can move. */
export function switchState(
  control: ControlName,
  person: { controls: readonly { control: string; lasting: boolean }[] },
  isOwner: boolean,
): SwitchState {
  const has = person.controls.find((c) => c.control === control);
  if (isOwner) return "open";
  if (ONLY_OWNER.includes(control)) return has ? "locked" : "hidden";
  // Without news there is no news at once either, and that is not theirs to take.
  const above = control === "JOURNALIST" && person.controls.some((c) => c.control === "TRUSTED_WRITER");
  return has?.lasting || above ? "locked" : "open";
}

export interface HalfDay {
  /** "1M" is the morning of day 1. */
  key: string;
  day: string;
  part: "morning" | "afternoon";
}

/** The half days of an event. Without a date yet there is nothing to choose from. */
export function halfDays(start: string | null | undefined, days: number, locale: string): HalfDay[] {
  if (!start) return [];
  const words = new Intl.DateTimeFormat(locale === "hi" ? "hi-IN" : "en-IN", {
    // Weekday names repeat in a longer event.
    ...(days > 7 ? { day: "numeric", month: "short" } : { weekday: "short" }),
    timeZone: "UTC",
  });
  return Array.from({ length: days }, (_, i) => {
    const date = new Date(`${start}T00:00:00Z`);
    date.setUTCDate(date.getUTCDate() + i);
    const day = words.format(date);
    return [
      { key: `${i + 1}M`, day, part: "morning" as const },
      { key: `${i + 1}A`, day, part: "afternoon" as const },
    ];
  }).flat();
}

export function toggled<T>(list: readonly T[], item: T): T[] {
  return list.includes(item) ? list.filter((x) => x !== item) : [...list, item];
}

export type TaskState = "free" | "asked" | "approved" | "notNeeded";

/** How one task stands for the person who looks at the page. */
export function taskState(task: Task, mine: { status: string; tasks: readonly string[]; approved_tasks: readonly string[] }): TaskState {
  if (!mine.tasks.includes(task)) return "free";
  if (mine.approved_tasks.includes(task)) return "approved";
  return mine.status === "WAITING" ? "asked" : "notNeeded";
}

/** Matches to choose from: for who is approved for scoring or waits for the answer. */
export function mayScore(mine: { status: string; tasks: readonly string[]; approved_tasks: readonly string[] }): boolean {
  const state = taskState("SCORER", mine);
  return mine.status !== "DECLINED" && (state === "asked" || state === "approved");
}

/** "Approve all" leaves out everyone under 18: the organizer decides about them one by one. */
export function forApproveAll<P extends { status: string; under_18: boolean }>(people: readonly P[]): P[] {
  return people.filter((p) => p.status === "WAITING" && !p.under_18);
}

/** Who gets the link of the WhatsApp group: in the team for something, and not under 18 (spec 053). */
export function canSeeGroup(p: { status: string; approved_tasks: readonly string[]; under_18: boolean }): boolean {
  return p.status !== "DECLINED" && p.approved_tasks.length > 0 && !p.under_18;
}

const HOUR = 60 * 60 * 1000;

/** A task tapped before signing in, kept in this tab while the person signs in. */
export function keptTask(raw: string | null, now: number): Task | null {
  const [task, at] = (raw ?? "").split("|");
  const age = now - Number(at);
  return TASKS.includes(task as Task) && age >= 0 && age < HOUR ? (task as Task) : null;
}

export function keepTask(task: Task, now: number): string {
  return `${task}|${now}`;
}
