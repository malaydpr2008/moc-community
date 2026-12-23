import { apiFetch, type VolunteerRecord } from "@moc-community/api-client";

/** Spec 055 story 4: only for site admins, and never kept on the phone. */
export const fetchVolunteerRecord = () => apiFetch<VolunteerRecord[]>("/api/v1/admin/volunteer-record/", { cache: "no-store" });

export const VOLUNTEER_RECORD_SHEET = "/api/v1/admin/volunteer-record/sheet/";
