import { apiFetch, type CleanUpPreview, type EmptyListsPreview, type PracticeEvent } from "@moc-community/api-client";

/** ADR 0011: what goes, and `seen`, which must still fit when the Admin confirms. */
export interface FreshStartChoice {
  /** Slug of the event that stays. */
  keep: string;
  games: boolean;
}

const eventUrl = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}/delete/`;
const FRESH = "/api/v1/admin/fresh-start/";

const post = (url: string, body: object) =>
  apiFetch<CleanUpPreview>(url, { method: "POST", body: JSON.stringify(body) });

export function previewEventDelete(slug: string) {
  return apiFetch<CleanUpPreview>(eventUrl(slug), { cache: "no-store" });
}

export function deleteEvent(slug: string, confirm: string, seen: string) {
  return post(eventUrl(slug), { confirm, seen });
}

export function previewFreshStart(choice: FreshStartChoice) {
  const qs = new URLSearchParams({
    keep: choice.keep,
    games: String(choice.games),
  });
  return apiFetch<CleanUpPreview>(`${FRESH}?${qs}`, { cache: "no-store" });
}

/** Spec 077: one group, one game, or with neither of them the whole event. */
export interface EmptyWhere {
  game: string;
  group: string;
}

const emptyUrl = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}/empty/`;
/** The whole event at once can take some seconds. */
const LIMIT_MS = 60_000;

/** What goes with all names there. Nothing is removed. */
export function previewEmptyLists(slug: string, { game, group }: EmptyWhere) {
  const qs = new URLSearchParams({ ...(game && { game }), ...(group && { group }) });
  return apiFetch<EmptyListsPreview>(`${emptyUrl(slug)}?${qs}`, { cache: "no-store", limitMs: LIMIT_MS });
}

/** Removes what the preview with this `seen` has shown, and nothing else. */
export function emptyLists(slug: string, { game, group }: EmptyWhere, body: { people: boolean; confirm: string; seen: string }) {
  return apiFetch<EmptyListsPreview>(emptyUrl(slug), {
    method: "POST",
    body: JSON.stringify({ game: game || null, group: group || null, ...body }),
    limitMs: LIMIT_MS,
  });
}

const PRACTICE = "/api/v1/admin/practice-event/";

/** Spec 054 story 5: the hidden event with made-up people. */
export const getPracticeEvent = () => apiFetch<PracticeEvent>(PRACTICE, { cache: "no-store" });
/** Makes it, or fills it again from the start. */
export const makePracticeEvent = () => apiFetch<PracticeEvent>(PRACTICE, { method: "POST" });
export const removePracticeEvent = () => apiFetch<PracticeEvent>(PRACTICE, { method: "DELETE" });

export function freshStart(choice: FreshStartChoice, confirm: string, seen: string) {
  return post(FRESH, { ...choice, confirm, seen });
}
