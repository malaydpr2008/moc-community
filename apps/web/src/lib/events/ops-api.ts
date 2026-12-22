/**
 * Spec 024 (Waves 1 & 2): Typed API helpers for festival registration lifecycle,
 * participation cap settings, Excel export/import, parallel live schedule,
 * and per-activity Mark Live controls.
 */

import {
  apiFetch,
  type DrawInfo,
  type FestivalDetail,
  getCsrfToken,
  type components,
} from "@moc-community/api-client";
import {
  festivalRegistrationTemplateUrl,
  type RegistrationImportResult,
} from "@/lib/events/api";

export type RegistrationStateAction = components["schemas"]["FestivalRegistrationActionEnum"];
export type RegistrationStateResponse = components["schemas"]["RegistrationStateResponse"];
export type RegistrationsExportMode = "public" | "staff" | "translation";
export type RegistrationImportMode = "import" | "enrich";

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
export type FestivalSettingsPatch = components["schemas"]["PatchedFestivalList"];
type ScheduleActionRequest = components["schemas"]["ScheduleActionRequest"];
export type ScheduleActionBody = Pick<ScheduleActionRequest, "action"> &
  Partial<Omit<ScheduleActionRequest, "action">>;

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

export function updateFestivalSettings(slug: string, payload: FestivalSettingsPatch) {
  return apiFetch<FestivalDetail>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

function sanitizeFilename(raw: string): string {
  return raw
    .replace(/[\u0000-\u001f\u007f]/g, "")
    .replace(/[\\/<>:"|?*]/g, "_")
    .trim()
    .replace(/[. ]+$/g, "");
}

function parseFilenameFromHeader(header: string | null, fallback: string): string {
  const safeFallback = sanitizeFilename(fallback) || "download.xlsx";
  if (!header) return safeFallback;
  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf8Match?.[1]) {
    try {
      const decoded = sanitizeFilename(decodeURIComponent(utf8Match[1]));
      if (decoded) return decoded;
    } catch {
      // Fall through to plain filename match.
    }
  }
  const plainMatch = /filename="([^"]+)"|filename=([^;]+)/i.exec(header);
  const candidate = sanitizeFilename(plainMatch?.[1] ?? plainMatch?.[2] ?? "");
  return candidate || safeFallback;
}

export type ExcelDownloadErrorKind = "unauthorized" | "forbidden" | "failed";

export interface ExcelDownloadResult {
  ok: boolean;
  status: number;
  filename?: string;
  error?: string;
  errorKind?: ExcelDownloadErrorKind;
  code?: string;
  reason?: string;
}

export async function downloadExcelBlob(
  url: string,
  fallbackFilename: string,
  body?: FormData,
): Promise<ExcelDownloadResult> {
  let res: Response;
  try {
    res = await fetch(url, {
      method: body ? "POST" : "GET",
      credentials: "include",
      ...(body ? { body, headers: { "X-CSRFToken": getCsrfToken() } } : {}),
    });
  } catch {
    return { ok: false, status: 0, error: "Network error", errorKind: "failed" };
  }

  if (!res.ok) {
    const errorKind: ExcelDownloadErrorKind =
      res.status === 401 ? "unauthorized" : res.status === 403 ? "forbidden" : "failed";
    let error = `Download failed (${res.status})`;
    let code: string | undefined;
    let reason: string | undefined;
    try {
      const body = (await res.json()) as {
        detail?: unknown;
        code?: unknown;
        reason?: unknown;
      };
      if (body && typeof body.code === "string") code = body.code;
      if (body && typeof body.reason === "string") reason = body.reason;
      if (body && body.detail) error = String(body.detail);
      else if (code) error = code;
    } catch {
      // Keep status-based fallback message.
    }
    return { ok: false, status: res.status, error, errorKind, code, reason };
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
  moduleId?: string,
  bilingual?: boolean,
) {
  const qs = new URLSearchParams({ mode });
  if (categoryId) qs.set("category", categoryId);
  if (moduleId) qs.set("module", moduleId);
  if (bilingual && (mode === "public" || mode === "staff")) {
    qs.set("bilingual", "1");
  }
  const url = `/api/v1/festivals/${encodeURIComponent(slug)}/exports/registrations.xlsx?${qs.toString()}`;
  const suffix = bilingual && (mode === "public" || mode === "staff") ? `${mode}-bilingual` : mode;
  return downloadExcelBlob(url, `${slug}-registrations-${suffix}.xlsx`);
}

export interface RegistrationImportUploadOptions {
  moduleId?: string;
  onMatch?: "update" | "skip";
  mode?: RegistrationImportMode;
  createMissingCategories?: boolean;
  overrideCap?: boolean;
  skipRowKeys?: string[];
}

export async function previewRegistrationImport(
  slug: string,
  file: File,
  opts?: RegistrationImportUploadOptions,
) {
  const form = new FormData();
  form.append("file", file);
  if (opts?.moduleId) form.append("module_id", opts.moduleId);
  if (opts?.onMatch) form.append("on_match", opts.onMatch);
  if (opts?.mode) form.append("mode", opts.mode);
  if (opts?.skipRowKeys && opts.skipRowKeys.length > 0) {
    form.append("skip_row_keys", JSON.stringify(opts.skipRowKeys));
  }
  return apiFetch<RegistrationImportResult>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/registrations/import/preview/`,
    {
      method: "POST",
      body: form,
    },
  );
}

export async function commitRegistrationImport(
  slug: string,
  file: File,
  opts?: RegistrationImportUploadOptions,
) {
  const form = new FormData();
  form.append("file", file);
  if (opts?.moduleId) form.append("module_id", opts.moduleId);
  if (opts?.onMatch) form.append("on_match", opts.onMatch);
  if (opts?.mode) form.append("mode", opts.mode);
  if (opts?.createMissingCategories !== undefined) {
    form.append("create_missing_categories", opts.createMissingCategories ? "true" : "false");
  }
  if (opts?.overrideCap !== undefined) {
    form.append("override_cap", opts.overrideCap ? "true" : "false");
  }
  if (opts?.skipRowKeys && opts.skipRowKeys.length > 0) {
    form.append("skip_row_keys", JSON.stringify(opts.skipRowKeys));
  }
  return apiFetch<RegistrationImportResult>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/registrations/import/commit/`,
    {
      method: "POST",
      body: form,
    },
  );
}

/** Spec 033 (FR-023): the rows that were left out, as uploaded, with the reason beside each. */
export function downloadLeftOutRows(slug: string, file: File, reasons: Record<string, string>) {
  const form = new FormData();
  form.append("file", file);
  form.append("reasons", JSON.stringify(reasons));
  return downloadExcelBlob(
    `/api/v1/festivals/${encodeURIComponent(slug)}/registrations/import/left-out/`,
    `${slug}-left-out.xlsx`,
    form,
  );
}

/** Spec 033 (FR-026): one row per person. Staff only: it holds phones and fathers' names. */
export function downloadPeopleList(slug: string) {
  return downloadExcelBlob(
    `/api/v1/festivals/${encodeURIComponent(slug)}/people/list.xlsx`,
    `${slug}-people.xlsx`,
  );
}

export function downloadRegistrationTemplate(slug: string, moduleId?: string) {
  const url = festivalRegistrationTemplateUrl(slug, moduleId);
  const fallback = moduleId
    ? `${slug}-${moduleId}-registrations-template.xlsx`
    : `${slug}-registrations-template.xlsx`;
  return downloadExcelBlob(url, fallback);
}

export function downloadBracketsExcel(slug: string) {
  const url = `/api/v1/festivals/${encodeURIComponent(slug)}/exports/brackets.xlsx`;
  return downloadExcelBlob(url, `${slug}-brackets.xlsx`);
}

export function downloadPaymentReconciliationExcel(
  slug: string,
  params?: { status?: string; module?: string; q?: string },
) {
  const qs = new URLSearchParams();
  if (params?.status) qs.set("status", params.status);
  if (params?.module) qs.set("module", params.module);
  const q = params?.q?.trim();
  if (q) qs.set("q", q);
  const query = qs.toString() ? `?${qs.toString()}` : "";
  const url = `/api/v1/festivals/${encodeURIComponent(slug)}/exports/payment-reconciliation.xlsx${query}`;
  return downloadExcelBlob(url, `${slug}-payment-reconciliation.xlsx`);
}

export function downloadCategoryBracketExcel(categoryId: string) {
  const url = `/api/v1/categories/${encodeURIComponent(categoryId)}/draw/export.xlsx`;
  return downloadExcelBlob(url, `bracket-${categoryId}.xlsx`);
}

export function downloadDrawTemplate(categoryId: string) {
  const url = `/api/v1/categories/${encodeURIComponent(categoryId)}/draw/template.xlsx`;
  return downloadExcelBlob(url, `bracket-template-${categoryId}.xlsx`);
}

function withApiErrorMeta<T>(
  result: Awaited<ReturnType<typeof apiFetch<T>>>,
) {
  const body = result.errorBody;
  const code = body && typeof body.code === "string" ? body.code : undefined;
  const reason = body && typeof body.reason === "string" ? body.reason : undefined;
  return { ...result, code, reason };
}

export async function previewBracketImport(categoryId: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  const res = await apiFetch<BracketImportPreview>(
    `/api/v1/categories/${encodeURIComponent(categoryId)}/draw/import/preview/`,
    {
      method: "POST",
      body: form,
    },
  );
  return withApiErrorMeta(res);
}

export async function commitBracketImport(categoryId: string, file: File, lockDraw = false) {
  const form = new FormData();
  form.append("file", file);
  form.append("lock_draw", lockDraw ? "true" : "false");
  const res = await apiFetch<DrawInfo>(
    `/api/v1/categories/${encodeURIComponent(categoryId)}/draw/import/commit/`,
    {
      method: "POST",
      body: form,
    },
  );
  return withApiErrorMeta(res);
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
