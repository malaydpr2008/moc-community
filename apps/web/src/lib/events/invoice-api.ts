import {
  apiFetch,
  type BuildTeam,
  type CardsMade,
  type CashSheet,
  type EventPeople,
  type HideEmptyGroups,
  type ImportUndone,
  type Invoice,
  type InvoiceLink,
  type InvoicePhotoSent,
  type MarkedPaid,
  type MarkInvoicesPaid,
  type MoneyTotals,
  type PairDecision,
  type PastImport,
  type Readiness,
  type StaffInvoiceList,
} from "@moc-community/api-client";

const event = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}`;

/** The page address of an invoice. The secret is after `#`, so it is never sent for the page. */
export function invoicePath(slug: string, token: string): string {
  return `/events/${encodeURIComponent(slug)}/invoice#${token}`;
}

export function invoiceUrl(locale: string, slug: string, token: string): string {
  const path = `${locale === "hi" ? "/hi" : ""}${invoicePath(slug, token)}`;
  return typeof window === "undefined" ? path : `${window.location.origin}${path}`;
}

export function fetchInvoice(token: string) {
  return apiFetch<Invoice>(`/api/v1/invoices/${encodeURIComponent(token)}/`, { cache: "no-store" });
}

/** Spec 033: "I have already paid": the screenshot goes with everything still due. */
export function sendInvoicePhoto(token: string, image: File, note: string) {
  const form = new FormData();
  form.append("image", image);
  if (note) form.append("transaction_note", note);
  return apiFetch<InvoicePhotoSent>(`/api/v1/invoices/${encodeURIComponent(token)}/photo/`, {
    method: "POST",
    body: form,
  });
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

export function makePeopleCards(slug: string) {
  return apiFetch<CardsMade>(`${event(slug)}/people/cards/`, { method: "POST" });
}

export function fetchMyInvoice(slug: string) {
  return apiFetch<InvoiceLink>(`${event(slug)}/my-invoice/`, { cache: "no-store" });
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

export function giveInvoiceAgain(slug: string, who: { member_id?: string; number?: string }) {
  return apiFetch<InvoiceLink>(`${event(slug)}/invoices/`, {
    method: "POST",
    body: JSON.stringify(who),
  });
}

export function fetchMoney(slug: string) {
  return apiFetch<MoneyTotals>(`${event(slug)}/money/`, { cache: "no-store" });
}

export function fetchCashSheet(slug: string, moduleIds: readonly string[] = []) {
  const qs = new URLSearchParams(moduleIds.map((id) => ["module_id", id]));
  return apiFetch<CashSheet>(`${event(slug)}/cash-sheet/${moduleIds.length > 0 ? `?${qs}` : ""}`, {
    cache: "no-store",
  });
}

export function markInvoicesPaid(slug: string, body: MarkInvoicesPaid) {
  return apiFetch<MarkedPaid>(`${event(slug)}/invoices/paid/`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function undoInvoicePaid(slug: string, body: { number: string; reason: string }) {
  return apiFetch<{ amount: number }>(`${event(slug)}/invoices/paid/undo/`, {
    method: "POST",
    body: JSON.stringify(body),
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
