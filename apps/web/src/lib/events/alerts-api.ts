import { apiFetch, type AccessList, type MyAlerts, type PersonAccess, type PersonScoring, type SwitchRight } from "@moc-community/api-client";

const fresh = { cache: "no-store" } as const;
const access = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}/access/`;

export const fetchMyAlerts = () => apiFetch<MyAlerts>("/api/v1/me/alerts/", fresh);

export const fetchAccess = (slug: string, text: string) =>
  apiFetch<AccessList>(`${access(slug)}${text ? `?q=${encodeURIComponent(text)}` : ""}`, fresh);

/** What this person scores now, and the matches an admin may give them (spec 067). */
export const fetchPersonScoring = (slug: string, memberId: string) =>
  apiFetch<PersonScoring>(`${access(slug)}${memberId}/scoring/`, fresh);

export const switchRight = (slug: string, memberId: string, body: SwitchRight) =>
  apiFetch<PersonAccess>(`${access(slug)}${memberId}/`, { method: "POST", body: JSON.stringify(body) });
