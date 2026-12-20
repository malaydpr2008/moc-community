/**
 * Spec 024 (Waves 1 & 2): Typed API helpers for festival registration lifecycle,
 * participation cap settings, Excel export/import, parallel live schedule,
 * and per-activity Mark Live controls.
 */

import {
  apiFetch,
  type DrawInfo,
  type FestivalDetail,
  type components,
} from "@moc-community/api-client";

export type RegistrationStateAction = components["schemas"]["FestivalRegistrationActionEnum"];
export type RegistrationStateResponse = components["schemas"]["RegistrationStateResponse"];
export type RegistrationsExportMode = "public" | "staff";

export type ActivityLiveStatus = components["schemas"]["ActivityLiveStatusEnum"];
export type ModuleLiveStatusResponse = components["schemas"]["ModuleLiveStatusResponse"];
export type LiveModuleSummary = components["schemas"]["LiveModule"];

export type BracketImportPreview = components["schemas"]["BracketImportPreview"];
export type BracketImportPairing = components["schemas"]["BracketImportPairing"];

export type FestivalScheduleResponse = components["schemas"]["FestivalScheduleResponse"];
export type ScheduleTrack = components["schemas"]["ScheduleTrack"];
export type ScheduleBlock = components["schemas"]["ScheduleBlock"];
export type ScheduleBreak = components["schemas"]["ScheduleBreak"];
export type ScheduleTrackWrite = components["schemas"]["ScheduleTrackWrite"];
export type ScheduleBlockWrite = components["schemas"]["ScheduleBlockWrite"];
export type ScheduleBreakWrite = components["schemas"]["ScheduleBreakWrite"];
export type ScheduleBootstrapBody = Partial<components["schemas"]["ScheduleBootstrapRequest"]>;
export type ScheduleActionBody = {
  action: components["schemas"]["ScheduleActionRequestActionEnum"];
  day_number?: number;
  track_id?: string | null;
  break_id?: string | null;
  delta_minutes?: number;
  at?: string | null;
};

export function setFestivalRegistrationState(
  slug: string,
  action: RegistrationStateAction,
  publishIfDraft = true,
) {
  return apiFetch<RegistrationStateResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/registration-state/`,
    {
      method: "POST",
      body: JSON.stringify({ action, publish_if_draft: publishIfDraft }),
    },
  );
}

export function updateFestivalSettings(
  slug: string,
  payload: Partial<{
    title: string;
    title_hi: string;
    description: string;
    description_hi: string;
    venue_hi: string;
    setup_step: number;
    start_date: string | null;
    end_date: string | null;
    venue: string;
    is_published: boolean;
    status: string;
    who_can_join: "MEMBERS" | "STAFF";
    public_intake_open: boolean;
    max_sports_per_person: number | null;
    max_cultural_per_person: number | null;
    event_type_id: string | null;
    entries_open_at: string | null;
    entries_close_at: string | null;
  }>,
) {
  return apiFetch<FestivalDetail>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

function parseFilenameFromHeader(header: string | null, fallback: string): string {
  if (!header) return fallback;
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8Match?.[1]) {
    try {
      const decoded = decodeURIComponent(utf8Match[1].trim()).replace(/[\\/]/g, "_");
      if (decoded) return decoded;
    } catch {
      // Fall through to plain filename match.
    }
  }
  const plainMatch = /filename="([^"]+)"|filename=([^;]+)/i.exec(header);
  const candidate = (plainMatch?.[1] ?? plainMatch?.[2] ?? "").trim().replace(/[\\/]/g, "_");
  return candidate || fallback;
}

async function downloadExcelBlob(
  url: string,
  fallbackFilename: string,
): Promise<{ ok: boolean; status: number; filename?: string; error?: string }> {
  let res: Response;
  try {
    res = await fetch(url, {
      method: "GET",
      credentials: "include",
    });
  } catch {
    return { ok: false, status: 0, error: "Network error" };
  }

  if (!res.ok) {
    let error = `Download failed (${res.status})`;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (body && body.detail) error = String(body.detail);
    } catch {
      // Keep status-based fallback message.
    }
    return { ok: false, status: res.status, error };
  }

  const filename = parseFilenameFromHeader(res.headers.get("Content-Disposition"), fallbackFilename);
  const blob = await res.blob();
  if (typeof window !== "undefined" && typeof document !== "undefined") {
    const objectUrl = URL.createObjectURL(blob);
    try {
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = filename;
      anchor.rel = "noopener";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
    } finally {
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    }
  }

  return { ok: true, status: res.status, filename };
}

export function downloadRegistrationsExcel(
  slug: string,
  mode: RegistrationsExportMode = "public",
  categoryId?: string,
) {
  const qs = new URLSearchParams({ mode });
  if (categoryId) qs.set("category_id", categoryId);
  const url = `/api/v1/festivals/${encodeURIComponent(slug)}/exports/registrations.xlsx?${qs.toString()}`;
  return downloadExcelBlob(url, `${slug}-registrations-${mode}.xlsx`);
}

export function downloadBracketsExcel(slug: string) {
  const url = `/api/v1/festivals/${encodeURIComponent(slug)}/exports/brackets.xlsx`;
  return downloadExcelBlob(url, `${slug}-brackets.xlsx`);
}

export function downloadCategoryBracketExcel(categoryId: string) {
  const url = `/api/v1/categories/${encodeURIComponent(categoryId)}/draw/export.xlsx`;
  return downloadExcelBlob(url, `bracket-${categoryId}.xlsx`);
}

export function downloadDrawTemplate(categoryId: string) {
  const url = `/api/v1/categories/${encodeURIComponent(categoryId)}/draw/template.xlsx`;
  return downloadExcelBlob(url, `bracket-template-${categoryId}.xlsx`);
}

export function previewBracketImport(categoryId: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiFetch<BracketImportPreview>(
    `/api/v1/categories/${encodeURIComponent(categoryId)}/draw/import/preview/`,
    {
      method: "POST",
      body: form,
    },
  );
}

export function commitBracketImport(categoryId: string, file: File, lockDraw = false) {
  const form = new FormData();
  form.append("file", file);
  form.append("lock_draw", lockDraw ? "true" : "false");
  return apiFetch<DrawInfo>(
    `/api/v1/categories/${encodeURIComponent(categoryId)}/draw/import/commit/`,
    {
      method: "POST",
      body: form,
    },
  );
}

export function fetchFestivalSchedule(slug: string, day?: number) {
  const query = day !== undefined ? `?day=${encodeURIComponent(String(day))}` : "";
  return apiFetch<FestivalScheduleResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/schedule/${query}`,
  );
}

export function bootstrapSchedule(slug: string, body: ScheduleBootstrapBody = {}) {
  return apiFetch<FestivalScheduleResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/schedule/bootstrap/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function createScheduleTrack(slug: string, body: ScheduleTrackWrite) {
  return apiFetch<ScheduleTrack>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/schedule/tracks/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function updateScheduleTrack(id: string, body: Partial<ScheduleTrackWrite>) {
  return apiFetch<ScheduleTrack>(`/api/v1/schedule/tracks/${encodeURIComponent(id)}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function deleteScheduleTrack(id: string) {
  return apiFetch<null>(`/api/v1/schedule/tracks/${encodeURIComponent(id)}/`, {
    method: "DELETE",
  });
}

export function createScheduleBlock(trackId: string, body: ScheduleBlockWrite) {
  return apiFetch<ScheduleBlock>(
    `/api/v1/schedule/tracks/${encodeURIComponent(trackId)}/blocks/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function updateScheduleBlock(id: string, body: Partial<ScheduleBlockWrite>) {
  return apiFetch<ScheduleBlock>(`/api/v1/schedule/blocks/${encodeURIComponent(id)}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function deleteScheduleBlock(id: string) {
  return apiFetch<null>(`/api/v1/schedule/blocks/${encodeURIComponent(id)}/`, {
    method: "DELETE",
  });
}

export function createScheduleBreak(slug: string, body: ScheduleBreakWrite) {
  return apiFetch<ScheduleBreak>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/schedule/breaks/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function updateScheduleBreak(id: string, body: Partial<ScheduleBreakWrite>) {
  return apiFetch<ScheduleBreak>(`/api/v1/schedule/breaks/${encodeURIComponent(id)}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function deleteScheduleBreak(id: string) {
  return apiFetch<null>(`/api/v1/schedule/breaks/${encodeURIComponent(id)}/`, {
    method: "DELETE",
  });
}

export function runScheduleAction(slug: string, body: ScheduleActionBody) {
  return apiFetch<FestivalScheduleResponse>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/schedule/action/`,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
  );
}

export function setModuleLiveStatus(
  moduleId: string,
  liveStatus: ActivityLiveStatus,
  baseVersion?: number | null,
) {
  const payload: { live_status: ActivityLiveStatus; base_version?: number } = {
    live_status: liveStatus,
  };
  if (typeof baseVersion === "number") {
    payload.base_version = baseVersion;
  }
  return apiFetch<ModuleLiveStatusResponse>(
    `/api/v1/modules/${encodeURIComponent(moduleId)}/live-status/`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}
