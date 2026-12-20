/** Spec 011 Part D: the New event helper's steps. */

export const HELPER_STEPS = ["basics", "activities", "groups", "entries", "publish"] as const;
export type HelperStep = (typeof HELPER_STEPS)[number];

/** A step number from the address or the saved event, kept to 1-5 (0 or bad = the first). */
export function clampStep(value: unknown): number {
  const n = Number(value);
  return Number.isInteger(n) && n >= 1 && n <= HELPER_STEPS.length ? n : 1;
}

/** Where an event in the Events list opens: the helper at its saved step, else the dashboard. */
export function eventHref(festival: { slug: string; setup_step?: number | null }): string {
  const step = festival.setup_step ?? 0;
  return step >= 1 && step <= HELPER_STEPS.length
    ? `/work/events/${festival.slug}/setup?step=${step}`
    : `/work/events/${festival.slug}`;
}

/** The step to save after finishing one: the next, and 0 (set up) after the last. */
export function afterStep(step: number): number {
  return step >= HELPER_STEPS.length ? 0 : step + 1;
}

/** A limit typed in a box: a whole number above 0, else no limit. */
export function limitValue(text: string): number | null {
  const n = Number(text.trim());
  return text.trim() && Number.isInteger(n) && n > 0 ? n : null;
}
