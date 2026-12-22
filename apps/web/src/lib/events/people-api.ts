import {
  apiFetch,
  type BuildTeam,
  type CardsMade,
  type CashSheet,
  type EventPeople,
  type GiveWaiver,
  type HideEmptyGroups,
  type ImportUndone,
  type MyFamily,
  type PairDecision,
  type PastImport,
  type Readiness,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;

/** For the profile: my children, what waits for approval, and cards that fit my phone and email. */
export function fetchMyFamily() {
  return apiFetch<MyFamily>("/api/v1/me/family/", { cache: "no-store" });
}

export function removeMyChild(linkId: string) {
  return apiFetch(`/api/v1/me/children/${encodeURIComponent(linkId)}/`, { method: "DELETE" });
}

/** Staff only: it holds phones and fathers' names, so it is never kept on the phone. */
export function fetchPeople(slug: string) {
  return apiFetch<EventPeople>(`${event(slug)}/people/`, { cache: "no-store" });
}

export function decidePair(slug: string, body: PairDecision) {
  return apiFetch<EventPeople>(`${event(slug)}/people/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function giveFeeWaiver(slug: string, body: GiveWaiver) {
  return apiFetch<EventPeople>(`${event(slug)}/people/fee-waivers/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function takeBackFeeWaiver(slug: string, memberId: string) {
  return apiFetch<EventPeople>(
    `${event(slug)}/people/fee-waivers/${encodeURIComponent(memberId)}/`,
    { method: "DELETE" },
  );
}

export function makePeopleCards(slug: string) {
  return apiFetch<CardsMade>(`${event(slug)}/people/cards/`, { method: "POST" });
}

export function fetchCashSheet(slug: string, moduleIds: readonly string[] = []) {
  const qs = new URLSearchParams(moduleIds.map((id) => ["module_id", id]));
  return apiFetch<CashSheet>(`${event(slug)}/cash-sheet/${moduleIds.length > 0 ? `?${qs}` : ""}`, {
    cache: "no-store",
  });
}

export function fetchReadiness(slug: string) {
  return apiFetch<Readiness>(`${event(slug)}/readiness/`);
}

export function hideEmptyGroups(slug: string) {
  return apiFetch<HideEmptyGroups>(`${event(slug)}/hide-empty-groups/`, { method: "POST" });
}

export function buildTeam(categoryId: string, body: BuildTeam) {
  return apiFetch(`/api/v1/categories/${encodeURIComponent(categoryId)}/build-team/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/** Spec 033 (FR-024): the last uploaded sheets, and taking a wrong one back. */
export function fetchPastImports(slug: string) {
  return apiFetch<PastImport[]>(`${event(slug)}/registrations/imports/`);
}

export function undoImport(slug: string, id: string) {
  return apiFetch<ImportUndone>(
    `${event(slug)}/registrations/imports/${encodeURIComponent(id)}/undo/`,
    { method: "POST" },
  );
}
