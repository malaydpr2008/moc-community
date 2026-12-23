import { apiFetch, type DayPlan, type PlanSettings } from "@moc-community/api-client";

const url = (slug: string) => `/api/v1/festivals/${encodeURIComponent(slug)}/plan/`;

/** Spec 041. It needs the server: names of people are never kept on the phone. */
export const fetchPlan = (slug: string) => apiFetch<DayPlan>(url(slug), { cache: "no-store" });
/** Keeps the settings and shows the plan; the schedule stays as it is. */
export const tryPlan = (slug: string, chosen: PlanSettings) =>
  apiFetch<DayPlan>(url(slug), { method: "POST", body: JSON.stringify(chosen) });
/** Makes the plan the schedule. */
export const savePlan = (slug: string, chosen: PlanSettings) =>
  apiFetch<DayPlan>(url(slug), { method: "PUT", body: JSON.stringify(chosen) });
