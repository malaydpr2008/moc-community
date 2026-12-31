"use client";

import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Lock,
  Upload,
  X,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import {
  commitBracketImport,
  downloadCategoryBracketExcel,
  downloadDrawTemplate,
  previewBracketImport,
  type BracketImportPreview,
} from "@/lib/events/ops-api";
import { cn } from "@/lib/utils";

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export interface BracketExcelDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  categoryId: string;
  categoryName?: string;
  isLocked?: boolean;
  onImported: () => void | Promise<void>;
}

/**
 * Spec 024 (T026): Accessible dialog for Bracket / Draw Excel template download,
 * current-bracket export, validated upload preview, and atomic import commit.
 */
export function BracketExcelDialog({
  open,
  onOpenChange,
  categoryId,
  categoryName,
  isLocked = false,
  onImported,
}: BracketExcelDialogProps) {
  const t = useTranslations("bracketExcel");

  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<BracketImportPreview | null>(null);
  const [lockAfterImport, setLockAfterImport] = useState(false);
  const [downloading, setDownloading] = useState<"template" | "export" | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setNotice(null);
    setFile(null);
    setPreview(null);
    setLockAfterImport(false);
    if (fileInputRef.current) fileInputRef.current.value = "";
  }, [open, categoryId]);

  const isBusy = downloading !== null || previewing || committing;
  const MAX_UPLOAD_BYTES = 2 * 1024 * 1024;

  useEffect(() => {
    if (!open) return;
    const prevFocused =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const raf = window.requestAnimationFrame(() => {
      const target = dialogRef.current;
      if (!target) return;
      const focusables = Array.from(target.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));
      if (focusables.length > 0) focusables[0].focus();
      else target.focus();
    });
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (!isBusy) onOpenChange(false);
        return;
      }
      if (e.key !== "Tab") return;
      const target = dialogRef.current;
      if (!target) return;
      const focusables = Array.from(target.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));
      if (focusables.length === 0) {
        e.preventDefault();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey) {
        if (document.activeElement === first || !target.contains(document.activeElement)) {
          e.preventDefault();
          last.focus();
        }
      } else if (document.activeElement === last || !target.contains(document.activeElement)) {
        e.preventDefault();
        first.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      window.cancelAnimationFrame(raf);
      document.removeEventListener("keydown", onKeyDown);
      if (prevFocused && prevFocused.isConnected) prevFocused.focus();
    };
  }, [open, onOpenChange, isBusy]);

  if (!open) return null;

  const lockedBlocked = Boolean(
    isLocked || preview?.is_locked || preview?.has_started_matches,
  );

  const mapDownloadError = (status: number, fallbackKey: "downloadFailed" | "exportFailed") => {
    if (status === 401) return t("downloadUnauthorized");
    if (status === 403) return t("downloadForbidden");
    return t(fallbackKey);
  };

  const renderIssueErrorText = (err: Record<string, unknown>): string => {
    const code = String(err.code ?? "generic");
    const row = Number(err.row ?? 0);
    const value = String(err.value ?? err.reason ?? code);
    switch (code) {
      case "unknown_entry":
        return t("error.unknown_entry", { row, value });
      case "duplicate_entry":
        return t("error.duplicate_entry", { row, value });
      case "unpaired_entry":
        return t("error.unpaired_entry", { row, value });
      case "ambiguous_entry":
        return t("error.ambiguous_entry", { row, value });
      case "bye_only_knockout":
        return t("error.bye_only_knockout", { row });
      case "empty_half":
        return t("error.empty_half");
      case "two_byes":
        return t("error.two_byes", { row, value });
      case "missing_columns":
        return t("error.missing_columns", { value });
      case "empty_sheet":
        return t("error.empty_sheet");
      case "no_bracket":
        return t("error.no_bracket");
      case "empty_slots":
        return t("error.empty_slots", { value });
      case "too_few":
        return t("error.too_few", { value });
      case "group_too_small":
        return t("error.group_too_small", { value });
      case "invalid_group":
        return t("error.invalid_group", { row, value });
      case "file_required":
        return t("error.file_required");
      case "empty":
        return t("error.empty");
      case "too_big":
        return t("error.too_big");
      case "unreadable":
        return t("error.unreadable");
      case "unauthorized":
        return t("error.unauthorized");
      case "forbidden":
        return t("error.forbidden");
      case "invalidFileType":
        return t("error.invalidFileType");
      case "fileTooLarge":
        return t("error.fileTooLarge");
      case "draw_locked":
        return t("error.draw_locked");
      case "invalid_bracket_sheet":
        return t("error.invalid_bracket_sheet");
      default:
        return t("error.generic", { row, value });
    }
  };

  const mapUploadError = (
    status: number,
    errorCode: string | null,
    errorBody?: Record<string, unknown> | null,
    metaCode?: string,
    metaReason?: string,
  ): string => {
    if (status === 401) return t("error.unauthorized");
    if (status === 403) return t("error.forbidden");
    if (status === 409 || errorCode === "draw_locked" || metaCode === "draw_locked") {
      return t("error.draw_locked");
    }
    const reason = metaReason ?? (errorBody?.reason ? String(errorBody.reason) : null);
    if (reason === "empty" || reason === "too_big" || reason === "unreadable") {
      return t(`error.${reason}`);
    }
    if (Array.isArray(errorBody?.errors) && errorBody.errors.length > 0) {
      const first = errorBody.errors[0];
      if (first && typeof first === "object") {
        return renderIssueErrorText(first as Record<string, unknown>);
      }
    }
    const candidate =
      metaCode ?? (errorBody?.code ? String(errorBody.code) : errorCode ? String(errorCode) : "");
    if (
      candidate === "file_required" ||
      candidate === "empty" ||
      candidate === "too_big" ||
      candidate === "unreadable" ||
      candidate === "empty_sheet" ||
      candidate === "no_bracket" ||
      candidate === "invalid_bracket_sheet"
    ) {
      return t(`error.${candidate}`);
    }
    if (candidate === "invalid_group") {
      return t("error.invalid_group", {
        row: Number(errorBody?.row ?? 0),
        value: String(errorBody?.value ?? ""),
      });
    }
    if (candidate === "missing_columns") {
      return t("error.missing_columns", { value: String(errorBody?.value ?? "") });
    }
    if (candidate === "empty_slots" || candidate === "too_few" || candidate === "group_too_small") {
      return t(`error.${candidate}`, { value: String(errorBody?.value ?? errorBody?.count ?? "") });
    }
    return t("uploadFailed");
  };

  const validateFile = (chosen: File): string | null => {
    if (!chosen.name.toLowerCase().endsWith(".xlsx")) {
      return t("error.invalidFileType");
    }
    if (chosen.size === 0) {
      return t("error.empty");
    }
    if (chosen.size > MAX_UPLOAD_BYTES) {
      return t("error.fileTooLarge");
    }
    return null;
  };

  const handleDownloadTemplate = async () => {
    setDownloading("template");
    setError(null);
    setNotice(null);
    const res = await downloadDrawTemplate(categoryId);
    setDownloading(null);
    if (!res.ok) {
      setError(mapDownloadError(res.status, "downloadFailed"));
      return;
    }
    setNotice(t("exportDone"));
  };

  const handleExportCurrent = async () => {
    setDownloading("export");
    setError(null);
    setNotice(null);
    const res = await downloadCategoryBracketExcel(categoryId);
    setDownloading(null);
    if (!res.ok) {
      setError(mapDownloadError(res.status, "exportFailed"));
      return;
    }
    setNotice(t("exportDone"));
  };

  const runPreview = async (chosen: File) => {
    const fileErr = validateFile(chosen);
    if (fileErr) {
      setPreview(null);
      setError(fileErr);
      return;
    }
    setPreviewing(true);
    setError(null);
    setNotice(null);
    const res = await previewBracketImport(categoryId, chosen);
    setPreviewing(false);
    if (!res.ok || !res.data) {
      setPreview(null);
      setError(mapUploadError(res.status, res.error, res.errorBody, res.code, res.reason));
      return;
    }
    setPreview(res.data);
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const chosen = e.target.files?.[0] ?? null;
    setPreview(null);
    setError(null);
    setNotice(null);
    if (!chosen) {
      setFile(null);
      return;
    }
    const fileErr = validateFile(chosen);
    if (fileErr) {
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      setError(fileErr);
      return;
    }
    setFile(chosen);
    void runPreview(chosen);
  };

  const handleCommit = async () => {
    if (!file || !preview || !preview.can_commit || lockedBlocked) return;
    setCommitting(true);
    setError(null);
    setNotice(null);
    const res = await commitBracketImport(categoryId, file, lockAfterImport);
    setCommitting(false);
    if (!res.ok) {
      setError(mapUploadError(res.status, res.error, res.errorBody, res.code, res.reason));
      return;
    }
    setNotice(t("importSuccess"));
    setFile(null);
    setPreview(null);
    setLockAfterImport(false);
    if (fileInputRef.current) fileInputRef.current.value = "";
    await onImported();
  };

  const renderIssueError = (err: Record<string, unknown>, idx: number) => (
    <li key={idx}>{renderIssueErrorText(err)}</li>
  );

  const renderIssueWarning = (warn: Record<string, unknown>, idx: number) => {
    const code = String(warn.code ?? "generic");
    if (code === "unplaced_registered_entries") {
      const names = Array.isArray(warn.names)
        ? warn.names.map((n) => String(n)).join(", ")
        : String(warn.names ?? "");
      return (
        <li key={idx}>{t("warning.unplaced_registered_entries", { names })}</li>
      );
    }
    if (code === "padded_to_power_of_two") {
      return (
        <li key={idx}>
          {t("warning.padded_to_power_of_two", { places: Number(warn.places ?? 0) })}
        </li>
      );
    }
    return (
      <li key={idx}>
        {t("warning.generic", { row: Number(warn.row ?? 0), code })}
      </li>
    );
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="bracket-excel-dialog-title"
      onClick={() => {
        if (!isBusy) onOpenChange(false);
      }}
      className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        className="max-h-[90vh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-2xl bg-card p-5 shadow-xl focus:outline-none sm:p-6"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <h2
              id="bracket-excel-dialog-title"
              className="flex items-center gap-2 font-heading text-xl font-bold"
            >
              <FileSpreadsheet className="h-5 w-5 shrink-0 text-emerald-600" aria-hidden="true" />
              {t("dialogTitle")}
            </h2>
            {categoryName && (
              <p className="text-base font-semibold text-foreground">{categoryName}</p>
            )}
            <p className="text-base text-muted-foreground">{t("dialogHint")}</p>
          </div>
          <button
            type="button"
            disabled={isBusy}
            onClick={() => onOpenChange(false)}
            aria-label={t("close")}
            className="inline-flex min-h-12 min-w-12 shrink-0 items-center justify-center rounded-lg border border-border hover:bg-muted disabled:opacity-50"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        {/* Download Template & Export Current Bracket */}
        <div className="grid gap-2 sm:grid-cols-2">
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => void handleDownloadTemplate()}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
          >
            <Download className="h-4 w-4 shrink-0" aria-hidden="true" />
            {t("downloadTemplate")}
          </button>
          <button
            type="button"
            disabled={downloading !== null}
            onClick={() => void handleExportCurrent()}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
          >
            <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
            {t("exportSingle")}
          </button>
        </div>

        {lockedBlocked && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-amber-400 bg-amber-50 p-3 text-base font-medium text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
          >
            <Lock className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("lockedWarning")}</span>
          </div>
        )}

        {/* Upload file */}
        <div className="space-y-2">
          <label className="flex min-h-24 cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed border-border p-4 text-center hover:border-primary focus-within:ring-2 focus-within:ring-primary focus-within:ring-offset-2">
            <Upload className="h-6 w-6 text-primary" aria-hidden="true" />
            <span className="text-base font-semibold">{file ? file.name : t("uploadLabel")}</span>
            <input
              ref={fileInputRef}
              type="file"
              accept=".xlsx"
              onChange={handleFileChange}
              className="sr-only"
            />
          </label>
          {file && (
            <button
              type="button"
              disabled={previewing}
              onClick={() => void runPreview(file)}
              className="inline-flex min-h-12 items-center gap-2 rounded-lg border border-border px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
            >
              {previewing ? t("previewing") : t("previewBtn")}
            </button>
          )}
        </div>

        {error && (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-rose-300 bg-rose-50 p-3 text-base font-medium text-rose-900 dark:bg-rose-950/40 dark:text-rose-100"
          >
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </p>
        )}

        {notice && (
          <p
            role="status"
            className="flex items-start gap-2 rounded-lg border border-emerald-300 bg-emerald-50 p-3 text-base font-medium text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-100"
          >
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{notice}</span>
          </p>
        )}

        {/* Preview results */}
        {preview && (
          <div className="space-y-4 rounded-xl border border-border bg-muted/20 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-heading text-lg font-bold">{t("previewTitle")}</h3>
              <div className="flex flex-wrap gap-2 text-sm font-semibold">
                <span className="rounded-full bg-primary/10 px-3 py-1 text-primary">
                  {t("pairingsCount", { count: preview.pairings.length })}
                </span>
                <span className="rounded-full bg-muted px-3 py-1 text-foreground">
                  {t("placesCount", { count: preview.places })}
                </span>
              </div>
            </div>

            {preview.errors.length > 0 && (
              <div className="space-y-1.5 rounded-lg border border-rose-300 bg-rose-50 p-3 text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100">
                <p className="text-base font-bold">{t("errorsTitle")}</p>
                <ul className="list-disc space-y-1 pl-5 text-base">
                  {preview.errors.map(renderIssueError)}
                </ul>
              </div>
            )}

            {preview.warnings.length > 0 && (
              <div className="space-y-1.5 rounded-lg border border-amber-300 bg-amber-50 p-3 text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
                <p className="text-base font-bold">{t("warningsTitle")}</p>
                <ul className="list-disc space-y-1 pl-5 text-base">
                  {preview.warnings.map(renderIssueWarning)}
                </ul>
              </div>
            )}

            {preview.pairings.length > 0 && (
              <ul className="space-y-2">
                {preview.pairings.map((p, idx) => (
                  <li
                    key={`${p.match_number}-${p.group}-${idx}`}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-card px-3 py-2.5 text-base"
                  >
                    <span className="text-sm font-semibold text-muted-foreground">
                      {p.group ? `${t("groupLabel", { group: p.group })} · ` : ""}
                      {t("matchLabel", { number: p.match_number })}
                    </span>
                    <span className="font-semibold">
                      <span className={cn(p.side_a === "BYE" && "italic text-muted-foreground")}>
                        {p.side_a === "BYE" ? t("bye") : p.side_a || "—"}
                      </span>
                      {Boolean(p.side_b) && (
                        <>
                          {" "}
                          <span className="font-normal text-muted-foreground">vs</span>{" "}
                          <span className={cn(p.side_b === "BYE" && "italic text-muted-foreground")}>
                            {p.side_b === "BYE" ? t("bye") : p.side_b || "—"}
                          </span>
                        </>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            )}

            <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-border bg-background px-3 text-base">
              <input
                type="checkbox"
                checked={lockAfterImport}
                disabled={lockedBlocked}
                onChange={(e) => setLockAfterImport(e.target.checked)}
                className="h-5 w-5"
              />
              <span>{t("lockAfterImport")}</span>
            </label>

            <div className="grid gap-2 sm:grid-cols-2">
              <button
                type="button"
                disabled={!preview.can_commit || lockedBlocked || committing}
                onClick={() => void handleCommit()}
                className="min-h-12 rounded-xl bg-primary px-4 text-base font-bold text-primary-foreground disabled:opacity-50"
              >
                {committing ? t("committing") : t("commitBtn")}
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={() => onOpenChange(false)}
                className="min-h-12 rounded-xl border border-border px-4 text-base font-semibold hover:bg-muted disabled:opacity-50"
              >
                {t("close")}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
