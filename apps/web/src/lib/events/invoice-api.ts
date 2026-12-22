import {
  apiFetch,
  type BuildTeam,
  type CardsMade,
  type CashSheet,
  type EventPeople,
  type GiveWaiver,
  type HideEmptyGroups,
  type ImportUndone,
  type Invoice,
  type MyInvoices,
  type PairDecision,
  type PastImport,
  type Readiness,
  type StaffInvoiceList,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;

/** Whose invoice: nobody means my own. By person number or team it opens for everyone. */
export interface InvoiceOf {
  /** Someone on the public list, such as P-0427. */
  personNumber?: string;
  /** A child linked to me. */
  memberId?: string;
  /** The entry of a team. */
  teamEntryId?: string;
}

export function invoicePath(slug: string, of: InvoiceOf = {}): string {
  const qs = new URLSearchParams();
  if (of.personNumber) qs.set("person", of.personNumber);
  if (of.memberId) qs.set("member", of.memberId);
  if (of.teamEntryId) qs.set("team", of.teamEntryId);
  return `/events/${encodeURIComponent(slug)}/invoice${qs.size > 0 ? `?${qs}` : ""}`;
}

/** ADR 0007: the invoice of anyone on the public list, without signing in. */
export function fetchPublicInvoice(slug: string, of: Pick<InvoiceOf, "personNumber" | "teamEntryId">) {
  const qs = new URLSearchParams();
  if (of.personNumber) qs.set("person", of.personNumber);
  else if (of.teamEntryId) qs.set("registration_id", of.teamEntryId);
  return apiFetch<Invoice>(`${event(slug)}/invoice/?${qs}`, { cache: "no-store" });
}

/** Only the person and a parent linked to them get an answer (ADR 0003). */
export function fetchMyInvoice(slug: string, of: Pick<InvoiceOf, "memberId"> = {}) {
  const qs = new URLSearchParams();
  if (of.memberId) qs.set("member_id", of.memberId);
  return apiFetch<Invoice>(`${event(slug)}/my-invoice/${qs.size > 0 ? `?${qs}` : ""}`, {
    cache: "no-store",
  });
}

/** For the profile: my events, my children's, and the cards that fit my phone number and email. */
export function fetchMyInvoices() {
  return apiFetch<MyInvoices>("/api/v1/me/invoices/", { cache: "no-store" });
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

export function fetchStaffInvoices(
  slug: string,
  params: { kind: "PERSON" | "TEAM"; moduleId?: string; q?: string },
) {
  const qs = new URLSearchParams({ kind: params.kind });
  if (params.moduleId) qs.set("module_id", params.moduleId);
  if (params.q) qs.set("q", params.q);
  return apiFetch<StaffInvoiceList>(`${event(slug)}/invoices/?${qs}`, { cache: "no-store" });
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
