"use client";

import type { ActivityModule } from "@moc-community/api-client";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  ExternalLink,
  FileSpreadsheet,
  Info,
  Loader2,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";

import { dateInWords } from "@/lib/birth-date";
import { PastImports } from "@/components/domain/events/past-imports";
import { Link } from "@/i18n/routing";
import {
  fetchCategoryModules,
  type RegistrationImportProblem,
  type RegistrationImportResult,
  type RegistrationImportRow,
  type RegistrationImportWarning,
} from "@/lib/events/api";
import {
  commitRegistrationImport,
  downloadLeftOutRows,
  downloadRegistrationsExcel,
  downloadRegistrationTemplate,
  previewRegistrationImport,
  type ExcelDownloadResult,
  type RegistrationImportMode,
  type RegistrationsExportMode,
} from "@/lib/events/ops-api";
import { reasonsBySheetRow, rowsToHold } from "@/lib/events/import-held";
import type { CategoryModuleItem } from "@/lib/library";
import { pickField } from "@/lib/pick";
import { cn } from "@/lib/utils";

const MAX_UPLOAD_BYTES = 2 * 1024 * 1024;
const ALLOWED_EXT_RE = /\.(xlsx|csv)$/i;

const ERROR_CODES = new Set([
  "bad_file",
  "too_big",
  "too_many_rows",
  "no_name_column",
  "missing_categories_not_confirmed",
  "cap_exceeded_not_overridden",
  "activity_live_locked",
  "lists_locked",
]);

export interface RegistrationExcelPanelProps {
  festivalSlug: string;
  modules: ActivityModule[];
  onImported?: () => void | Promise<void>;
  onSelectCategory?: (categoryId: string, moduleId?: string) => void;
}

function humanizeToken(raw: string): string {
  return raw
    .trim()
    .replace(/[-_]+/g, " ")
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function StepCard({
  step,
  title,
  hint,
  active = true,
  children,
}: {
  step: number;
  title: string;
  hint?: string;
  active?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section
      className={cn(
        "space-y-3 rounded-xl border bg-background p-4 sm:p-5",
        active ? "border-border" : "border-border/70 opacity-80",
      )}
    >
      <div className="flex items-start gap-3">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-sm font-bold text-primary-foreground">
          {step}
        </span>
        <div className="min-w-0 space-y-0.5">
          <h3 className="font-heading text-base font-bold text-foreground sm:text-lg">{title}</h3>
          {hint && <p className="text-base text-muted-foreground">{hint}</p>}
        </div>
      </div>
      {children}
    </section>
  );
}

type ExtendedRowAction =
  | RegistrationImportRow["registration_action"]
  | "unmatched"
  | "ambiguous";

function rowActionValue(row: RegistrationImportRow): ExtendedRowAction {
  return row.registration_action as ExtendedRowAction;
}

function actionBadgeClass(action: ExtendedRowAction): string {
  switch (action) {
    case "new":
      return "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200";
    case "update":
      return "bg-sky-100 text-sky-900 dark:bg-sky-950/60 dark:text-sky-200";
    case "pair_linked":
      return "bg-violet-100 text-violet-900 dark:bg-violet-950/60 dark:text-violet-200";
    case "looking_for_partner":
      return "bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-100";
    case "ambiguous":
      return "bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-100";
    case "unmatched":
      return "bg-stone-200 text-stone-800 dark:bg-stone-800 dark:text-stone-200";
    case "problem":
      return "bg-rose-100 text-rose-900 dark:bg-rose-950/60 dark:text-rose-200";
    default:
      return "bg-muted text-muted-foreground";
  }
}

function hasRegistrationChange(row: RegistrationImportRow): boolean {
  return (
    row.registration_action === "new" ||
    row.registration_action === "update" ||
    row.registration_action === "looking_for_partner" ||
    row.registration_action === "pair_linked"
  );
}

/**
 * Spec 025 (T026): 4-step guided workflow for Festival Registration Excel
 * template download, public/staff export, forgiving upload preview, and atomic import.
 */
export function RegistrationExcelPanel({
  festivalSlug,
  modules,
  onImported,
  onSelectCategory,
}: RegistrationExcelPanelProps) {
  const t = useTranslations("registrationExcel");
  const locale = useLocale();

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const requestSeqRef = useRef(0);
  const lastConfirmedSkipRowKeysRef = useRef<string[]>([]);

  const [formatModules, setFormatModules] = useState<CategoryModuleItem[]>([]);
  const [moduleId, setModuleId] = useState("");
  const [onMatch, setOnMatch] = useState<"update" | "skip">("update");
  const [importMode, setImportMode] = useState<RegistrationImportMode>("import");
  const [includeBilingualExport, setIncludeBilingualExport] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  const [preview, setPreview] = useState<RegistrationImportResult | null>(null);
  const [savedResult, setSavedResult] = useState<RegistrationImportResult | null>(null);
  const [savedMode, setSavedMode] = useState<RegistrationImportMode>("import");
  const [skipRowKeys, setSkipRowKeys] = useState<string[]>([]);
  // Spec 033: why rows were left out by the first check. The second check, without them, no longer says.
  const [heldTexts, setHeldTexts] = useState<ReadonlyMap<string, string>>(new Map());
  const [leftOut, setLeftOut] = useState<{ file: File; reasons: Record<string, string> } | null>(
    null,
  );
  const [createMissingCategories, setCreateMissingCategories] = useState(false);
  const [overrideCap, setOverrideCap] = useState(false);
  const [showIssuesOnly, setShowIssuesOnly] = useState(false);

  const [previewing, setPreviewing] = useState(false);
  const [previewStale, setPreviewStale] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [downloadBusy, setDownloadBusy] = useState<
    "template" | "leftOut" | RegistrationsExportMode | null
  >(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [downloadNotice, setDownloadNotice] = useState<string | null>(null);
  const [leftOutError, setLeftOutError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    void fetchCategoryModules("FORMAT")
      .then((res) => {
        if (!active) return;
        if (res.ok && res.data) setFormatModules(res.data);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const formatLabelBySlug = useMemo(() => {
    const map = new Map<string, string>();
    for (const fm of formatModules) {
      const label = pickField(locale, fm, "name");
      if (fm.slug) map.set(fm.slug.trim().toLowerCase(), label);
      if (fm.name) map.set(fm.name.trim().toLowerCase(), label);
      if (fm.name_hi) map.set(fm.name_hi.trim().toLowerCase(), label);
    }
    return map;
  }, [formatModules, locale]);

  const formatMatchedField = (key: string): string => {
    const i18nKey = `field.${key}`;
    if (t.has(i18nKey)) return t(i18nKey);
    return humanizeToken(key);
  };

  const formatTickFormat = (slug: string): string => {
    const mapped = formatLabelBySlug.get(slug.trim().toLowerCase());
    if (mapped) return mapped;
    return humanizeToken(slug);
  };

  const skipSet = useMemo(() => new Set(skipRowKeys), [skipRowKeys]);

  const activeRows = useMemo(
    () => (preview ? preview.rows.filter((row) => !skipSet.has(row.row_key)) : []),
    [preview, skipSet],
  );

  const unskippedProblems = useMemo(
    () => activeRows.filter((row) => row.problems.length > 0),
    [activeRows],
  );

  const activeMissingCategories = useMemo(() => {
    if (!preview) return [];
    const neededKeys = new Set(
      activeRows
        .map((row) => row.missing_category_key)
        .filter((key): key is string => Boolean(key)),
    );
    return preview.missing_categories.filter((mc) => neededKeys.has(mc.key));
  }, [preview, activeRows]);

  const hasUnskippedCapWarning = useMemo(
    () => activeRows.some((row) => row.warnings.some((w) => w.code === "cap_exceeded")),
    [activeRows],
  );

  const importRegistrationCount = useMemo(
    () => activeRows.filter(hasRegistrationChange).length,
    [activeRows],
  );

  const enrichUpdateCount = useMemo(
    () =>
      importMode === "enrich"
        ? activeRows.filter(
            (row) => row.registration_action === "update" || row.member_action === "update",
          ).length
        : 0,
    [activeRows, importMode],
  );

  const enrichUnmatchedCount = useMemo(
    () => activeRows.filter((row) => rowActionValue(row) === "unmatched").length,
    [activeRows],
  );

  const enrichAmbiguousCount = useMemo(
    () => activeRows.filter((row) => rowActionValue(row) === "ambiguous").length,
    [activeRows],
  );

  const importMemberChangeCount = preview
    ? preview.counts.members_new + preview.counts.members_update
    : 0;

  const activeMemberUpdateCount = useMemo(
    () => activeRows.filter((row) => row.member_action === "update").length,
    [activeRows],
  );

  const issueRowsCount = useMemo(
    () =>
      preview
        ? preview.rows.filter((row) => row.warnings.length > 0 || row.problems.length > 0).length
        : 0,
    [preview],
  );

  const visibleRows = useMemo(() => {
    if (!preview) return [];
    if (!showIssuesOnly) return preview.rows;
    return preview.rows.filter((row) => row.warnings.length > 0 || row.problems.length > 0);
  }, [preview, showIssuesOnly]);

  const unconfirmedMissingCategories =
    activeMissingCategories.length > 0 && !createMissingCategories;
  const unconfirmedCapOverride = hasUnskippedCapWarning && !overrideCap;
  const nothingToImport =
    importMode === "enrich"
      ? enrichUpdateCount === 0 && activeMemberUpdateCount === 0
      : importRegistrationCount === 0 && importMemberChangeCount === 0;

  const canCommit =
    Boolean(file) &&
    Boolean(preview) &&
    !previewing &&
    !previewStale &&
    !committing &&
    unskippedProblems.length === 0 &&
    !unconfirmedMissingCategories &&
    !unconfirmedCapOverride &&
    !nothingToImport;

  const mapDownloadError = (res: ExcelDownloadResult): string => {
    if (res.errorKind === "unauthorized" || res.status === 401) {
      return t("downloadUnauthorized");
    }
    if (res.errorKind === "forbidden" || res.status === 403) {
      return t("downloadForbidden");
    }
    return t("downloadFailed");
  };

  const handleDownload = async (kind: "template" | RegistrationsExportMode) => {
    setDownloadBusy(kind);
    setDownloadError(null);
    setDownloadNotice(null);
    try {
      const res =
        kind === "template"
          ? await downloadRegistrationTemplate(festivalSlug, moduleId || undefined)
          : await downloadRegistrationsExcel(
              festivalSlug,
              kind,
              undefined,
              moduleId || undefined,
              kind === "translation" ? false : includeBilingualExport,
            );
      if (!res.ok) {
        setDownloadError(mapDownloadError(res));
        return;
      }
      setDownloadNotice(t("downloadDone"));
    } catch {
      setDownloadError(t("downloadFailed"));
    } finally {
      setDownloadBusy(null);
    }
  };

  const savedCategories = useMemo(() => {
    if (!savedResult) return [];
    const byId = new Map<string, { id: string; label: string; moduleId?: string }>();
    const moduleIdByCatId = new Map<string, string>();
    for (const mod of modules) {
      for (const cat of mod.categories ?? []) {
        moduleIdByCatId.set(cat.id, mod.id);
      }
    }
    for (const created of savedResult.created_categories ?? []) {
      const label =
        locale === "hi" && created.name_hi ? created.name_hi : created.name || created.name_hi;
      if (created.id && !byId.has(created.id)) {
        byId.set(created.id, {
          id: created.id,
          label,
          moduleId: moduleIdByCatId.get(created.id),
        });
      }
    }
    for (const row of savedResult.rows ?? []) {
      if (!row.category_id || !hasRegistrationChange(row)) continue;
      if (byId.has(row.category_id)) continue;
      const label =
        row.activity_name && row.category_name
          ? `${row.activity_name} · ${row.category_name}`
          : row.category_name || row.activity_name;
      byId.set(row.category_id, {
        id: row.category_id,
        label,
        moduleId: moduleIdByCatId.get(row.category_id),
      });
    }
    return Array.from(byId.values());
  }, [savedResult, modules, locale]);

  const mapApiError = (
    status: number,
    errorText: string | null,
    errorBody?: Record<string, unknown> | null,
  ): string => {
    if (status === 401) return t("fileError.unauthorized");
    if (status === 403) return t("fileError.forbidden");
    const rawCode =
      errorBody && typeof errorBody.code === "string"
        ? errorBody.code
        : errorText
          ? errorText.trim()
          : "";
    if (ERROR_CODES.has(rawCode)) {
      return t(`fileError.${rawCode}`);
    }
    if (status === 409) return t("fileError.activity_live_locked");
    return t("fileError.generic");
  };

  const validateFile = (chosen: File): string | null => {
    if (!ALLOWED_EXT_RE.test(chosen.name)) return t("fileError.invalidFileType");
    if (chosen.size === 0) return t("fileError.bad_file");
    if (chosen.size > MAX_UPLOAD_BYTES) return t("fileError.fileTooLarge");
    return null;
  };

  const resetPreviewState = () => {
    requestSeqRef.current += 1;
    lastConfirmedSkipRowKeysRef.current = [];
    setPreviewing(false);
    setPreviewStale(false);
    setPreview(null);
    setSkipRowKeys([]);
    setHeldTexts(new Map());
    setCreateMissingCategories(false);
    setOverrideCap(false);
    setShowIssuesOnly(false);
  };

  const runPreview = async (
    targetFile: File,
    targetModuleId = moduleId,
    targetOnMatch = onMatch,
    targetSkipRowKeys?: string[],
    options?: {
      preservePreview?: boolean;
      revertSkipKeysTo?: string[];
      targetMode?: RegistrationImportMode;
    },
  ) => {
    const fileError = validateFile(targetFile);
    if (fileError) {
      resetPreviewState();
      setError(fileError);
      return;
    }
    const seq = ++requestSeqRef.current;
    setPreviewing(true);
    setError(null);
    setSavedResult(null);
    const activeMode = options?.targetMode ?? importMode;
    const res = await previewRegistrationImport(festivalSlug, targetFile, {
      moduleId: targetModuleId || undefined,
      onMatch: activeMode === "enrich" ? "update" : targetOnMatch,
      mode: activeMode,
      skipRowKeys: targetSkipRowKeys,
    });
    if (seq !== requestSeqRef.current) return;
    setPreviewing(false);
    if (!res.ok || !res.data) {
      if (options?.preservePreview) {
        const revertTo = options.revertSkipKeysTo ?? lastConfirmedSkipRowKeysRef.current;
        setSkipRowKeys(revertTo);
        setPreviewStale(true);
      } else {
        resetPreviewState();
      }
      setError(mapApiError(res.status, res.error, res.errorBody));
      return;
    }
    setPreviewStale(false);
    setPreview(res.data);
    if (options?.preservePreview) {
      lastConfirmedSkipRowKeysRef.current = [...(targetSkipRowKeys ?? [])];
    } else {
      lastConfirmedSkipRowKeysRef.current = [];
      setSkipRowKeys([]);
      setCreateMissingCategories(false);
      setOverrideCap(false);
      setShowIssuesOnly(false);
      const held = activeMode === "import" ? rowsToHold(res.data.rows) : new Map();
      setHeldTexts(
        new Map(
          res.data.rows
            .filter((row) => held.has(row.row_key))
            .map((row) => [row.row_key, heldText(row)]),
        ),
      );
      if (held.size > 0) {
        const keys = [...held.keys()];
        setSkipRowKeys(keys);
        // Check again without those rows, so the counts and pairs show what will really be saved.
        await runPreview(targetFile, targetModuleId, targetOnMatch, keys, {
          preservePreview: true,
          revertSkipKeysTo: [],
          targetMode: activeMode,
        });
      }
    }
  };

  const handleSelectedFile = (chosen: File | null) => {
    setSavedResult(null);
    setError(null);
    resetPreviewState();
    if (!chosen) {
      setFile(null);
      return;
    }
    const fileError = validateFile(chosen);
    if (fileError) {
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      setError(fileError);
      return;
    }
    setFile(chosen);
    void runPreview(chosen, moduleId, onMatch);
  };

  const handleToggleSkip = (rowKey: string) => {
    const prevKeys = lastConfirmedSkipRowKeysRef.current;
    const nextSkipRowKeys = skipRowKeys.includes(rowKey)
      ? skipRowKeys.filter((k) => k !== rowKey)
      : [...skipRowKeys, rowKey];
    setSkipRowKeys(nextSkipRowKeys);
    if (file) {
      void runPreview(file, moduleId, onMatch, nextSkipRowKeys, {
        preservePreview: true,
        revertSkipKeysTo: prevKeys,
        targetMode: importMode,
      });
    }
  };

  const handleCommit = async () => {
    if (!file || !canCommit) return;
    setCommitting(true);
    setError(null);
    const committedMode = importMode;
    const res = await commitRegistrationImport(festivalSlug, file, {
      moduleId: moduleId || undefined,
      onMatch: committedMode === "enrich" ? "update" : onMatch,
      mode: committedMode,
      createMissingCategories:
        committedMode === "enrich" ? false : activeMissingCategories.length > 0 && createMissingCategories,
      overrideCap: committedMode === "enrich" ? false : hasUnskippedCapWarning && overrideCap,
      skipRowKeys,
    });
    setCommitting(false);
    if (!res.ok || !res.data) {
      setError(mapApiError(res.status, res.error, res.errorBody));
      return;
    }
    setSavedMode(committedMode);
    const reasons = leftOutReasons();
    setLeftOut(Object.keys(reasons).length > 0 ? { file, reasons } : null);
    setSavedResult(res.data);
    resetPreviewState();
    setFile(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
    await onImported?.();
  };

  const handleReset = () => {
    setFile(null);
    setSavedResult(null);
    setError(null);
    resetPreviewState();
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const warningText = (warning: RegistrationImportWarning): string => {
    if (warning.code === "enrich_unmatched") return t("enrichUnmatched");
    if (warning.code === "enrich_ambiguous") return t("enrichAmbiguous");
    if (warning.code === "suggest_enrich_mode") return t("enrichModeHint");
    const meta = warning.meta ?? {};
    if (warning.code === "cap_exceeded" && meta.limit != null) {
      const bucket = String(meta.bucket ?? "");
      return t(`capExceeded.${bucket === "total" || bucket === "cultural" ? bucket : "sports"}`, {
        combined: Number(meta.combined ?? 0),
        limit: Number(meta.limit),
      });
    }
    if (warning.code === "maybe_same_person") {
      const place = String(meta.existing_village ?? "");
      return t("warning.maybe_same_person", {
        name: `${String(meta.existing_name ?? "")}${place ? ` (${place})` : ""}`,
      });
    }
    if (warning.code === "same_person") {
      return t("warning.same_person", {
        name: String(meta.existing_name ?? ""),
        number: String(meta.person_number ?? ""),
      });
    }
    if (warning.code === "day_or_month") {
      return t("warning.day_or_month", {
        value: String(meta.value ?? ""),
        date: dateInWords(String(meta.date ?? ""), locale),
      });
    }
    if (warning.code === "person_number_unknown") {
      return t("warning.person_number_unknown", { number: String(meta.number ?? "") });
    }
    const key = `warning.${warning.code}`;
    if (t.has(key)) return t(key);
    return warning.detail || t("warning.generic");
  };

  const problemText = (problem: RegistrationImportProblem): string => {
    if (problem.code === "missing_format" && problem.meta?.choices) {
      return t("problem.missing_format_choices", { choices: String(problem.meta.choices) });
    }
    const key = `problem.${problem.code}`;
    if (t.has(key)) return t(key);
    return problem.detail || t("problem.generic");
  };

  /** The reason that stays beside a row that was left out: its problem, or the rule it breaks. */
  const heldText = (row: RegistrationImportRow): string => {
    if (row.problems.length > 0) return row.problems.map(problemText).join(" ");
    const found = row.warnings.filter(
      (w) => w.code === "eligibility_gender" || w.code === "cap_exceeded",
    );
    if (found.length === 0) return t("heldSamePerson");
    return found
      .map((w) => (w.code === "eligibility_gender" ? t("heldGender") : warningText(w)))
      .join(" ");
  };

  const leftOutReasons = (): Record<string, string> =>
    reasonsBySheetRow(
      (preview?.rows ?? [])
        .filter((row) => skipSet.has(row.row_key))
        .map((row) => ({
          sourceRow: row.source_row,
          text: heldTexts.get(row.row_key) ?? t("skippedBadge"),
        })),
    );

  const saveLeftOut = async (from: { file: File; reasons: Record<string, string> }) => {
    setDownloadBusy("leftOut");
    setLeftOutError(null);
    const res = await downloadLeftOutRows(festivalSlug, from.file, from.reasons);
    setDownloadBusy(null);
    if (!res.ok) setLeftOutError(mapDownloadError(res));
  };

  const leftOutButton = (from: { file: File; reasons: Record<string, string> }) => (
    <div className="space-y-2">
      <button
        type="button"
        disabled={downloadBusy !== null}
        onClick={() => void saveLeftOut(from)}
        className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-card px-4 text-base font-semibold text-foreground hover:border-primary disabled:opacity-60"
      >
        <Download className="h-4 w-4 shrink-0" aria-hidden="true" />
        {downloadBusy === "leftOut" ? t("downloading") : t("leftOutDownload")}
      </button>
      {leftOutError && (
        <p role="alert" className="text-base font-medium text-rose-700 dark:text-rose-300">
          {leftOutError}
        </p>
      )}
    </div>
  );

  const heldNow = (preview?.rows ?? []).filter(
    (row) => skipSet.has(row.row_key) && heldTexts.has(row.row_key),
  ).length;

  const actionLabel = (
    action: ExtendedRowAction,
    context: "registration" | "member" = "registration",
  ): string => {
    if (action === "unmatched") return t("enrichUnmatched");
    if (action === "ambiguous") return t("enrichAmbiguous");
    if (importMode === "enrich" && action === "update" && context === "registration") {
      return t("enrichMatched");
    }
    const key = `rowAction.${action}`;
    return t.has(key) ? t(key) : action;
  };

  const summaryItems = preview
    ? [
        { key: "sourceRows", value: preview.counts.source_rows, tone: "stone" as const },
        { key: "expandedEntries", value: preview.counts.expanded_entries, tone: "stone" as const },
        { key: "membersNew", value: preview.counts.members_new, tone: "emerald" as const },
        { key: "membersUpdate", value: preview.counts.members_update, tone: "sky" as const },
        {
          key: "registrationsNew",
          value: preview.counts.registrations_new,
          tone: "emerald" as const,
        },
        {
          key: "registrationsUpdate",
          value: preview.counts.registrations_update,
          tone: "sky" as const,
        },
        {
          key: "registrationsSame",
          value: preview.counts.registrations_same,
          tone: "stone" as const,
        },
        {
          key: "lookingForPartner",
          value: preview.counts.looking_for_partner,
          tone: "amber" as const,
        },
        { key: "pairsLinked", value: preview.counts.pairs_linked, tone: "violet" as const },
        { key: "warnings", value: preview.counts.warnings, tone: "amber" as const },
        { key: "problems", value: preview.counts.problems, tone: "rose" as const },
      ]
    : [];

  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <h2 className="flex items-center gap-2 font-heading text-lg font-bold sm:text-xl">
          <FileSpreadsheet className="h-5 w-5 shrink-0 text-emerald-600" aria-hidden="true" />
          {t("title")}
        </h2>
        <p className="text-base text-muted-foreground">{t("subtitle")}</p>
      </div>

      {/* Step 1 — Download Template or Export */}
      <StepCard step={1} title={t("step1Title")} hint={t("step1Hint")}>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={downloadBusy !== null}
            onClick={() => void handleDownload("template")}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-primary bg-primary/10 px-4 text-base font-bold text-primary hover:bg-primary/15 disabled:opacity-60"
          >
            {downloadBusy === "template" ? (
              <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
            ) : (
              <Download className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
            {downloadBusy === "template" ? t("downloading") : t("downloadTemplate")}
          </button>
          <button
            type="button"
            disabled={downloadBusy !== null}
            onClick={() => void handleDownload("public")}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-card px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
          >
            {downloadBusy === "public" ? (
              <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
            ) : (
              <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
            {downloadBusy === "public" ? t("downloading") : t("exportPublic")}
          </button>
          <button
            type="button"
            disabled={downloadBusy !== null}
            onClick={() => void handleDownload("staff")}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-card px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
          >
            {downloadBusy === "staff" ? (
              <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
            ) : (
              <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
            {downloadBusy === "staff" ? t("downloading") : t("exportStaff")}
          </button>
          <button
            type="button"
            disabled={downloadBusy !== null}
            onClick={() => void handleDownload("translation")}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-sky-300 bg-sky-50 px-4 text-base font-semibold text-sky-950 hover:border-sky-500 disabled:opacity-60 dark:border-sky-800 dark:bg-sky-950/40 dark:text-sky-100"
          >
            {downloadBusy === "translation" ? (
              <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
            ) : (
              <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
            )}
            {downloadBusy === "translation" ? t("downloading") : t("exportTranslation")}
          </button>
        </div>
        <label className="flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border border-border bg-card px-3.5 py-2.5">
          <input
            type="checkbox"
            checked={includeBilingualExport}
            onChange={(e) => setIncludeBilingualExport(e.target.checked)}
            className="mt-1 h-5 w-5 shrink-0"
          />
          <span className="min-w-0">
            <span className="block text-base font-semibold text-foreground">
              {t("exportBilingualLabel")}
            </span>
            <span className="block text-base text-muted-foreground">
              {t("exportBilingualHint")}
            </span>
            <span className="block text-base text-muted-foreground">
              {t("exportPublic")} / {t("exportStaff")}
            </span>
          </span>
        </label>
        <p className="text-base text-muted-foreground">{t("exportTranslationHint")}</p>
        {downloadError && (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-rose-300 bg-rose-50 p-3 text-base font-medium text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100"
          >
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{downloadError}</span>
          </p>
        )}
        {downloadNotice && (
          <p
            role="status"
            className="rounded-xl bg-emerald-100 px-3 py-2 text-base font-semibold text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
          >
            {downloadNotice}
          </p>
        )}
        <p className="text-base text-muted-foreground">{t("exportPublicHint")}</p>
      </StepCard>

      {/* Step 2 — Upload Sheet */}
      <StepCard step={2} title={t("step2Title")} hint={t("step2Hint")} active={!savedResult}>
        <div className="grid gap-4 md:grid-cols-2">
          <label className="block space-y-1.5">
            <span className="text-base font-semibold">{t("activityLabel")}</span>
            <select
              value={moduleId}
              onChange={(e) => {
                const next = e.target.value;
                setModuleId(next);
                resetPreviewState();
                setSavedResult(null);
              }}
              className="min-h-12 w-full rounded-xl border border-border bg-card px-3 text-base"
            >
              <option value="">{t("allActivitiesOption")}</option>
              {modules.map((mod) => (
                <option key={mod.id} value={mod.id}>
                  {pickField(locale, mod, "name")}
                </option>
              ))}
            </select>
            <span className="block text-base text-muted-foreground">{t("activityHint")}</span>
          </label>

            <fieldset className={cn("space-y-1.5", importMode === "enrich" && "opacity-60")} disabled={importMode === "enrich"}>
            <legend className="text-base font-semibold">{t("onMatchLabel")}</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {(["update", "skip"] as const).map((choice) => (
                <label
                  key={choice}
                  className={cn(
                    "flex min-h-12 cursor-pointer items-start gap-2.5 rounded-xl border p-3",
                    onMatch === choice ? "border-primary bg-primary/5" : "border-border bg-card",
                  )}
                >
                  <input
                    type="radio"
                    name={`reg-excel-on-match-${festivalSlug}`}
                    checked={onMatch === choice}
                    onChange={() => {
                      setOnMatch(choice);
                      resetPreviewState();
                      setSavedResult(null);
                    }}
                    className="mt-1 h-5 w-5 shrink-0"
                  />
                  <span className="min-w-0">
                    <span className="block text-base font-semibold">
                      {choice === "update" ? t("onMatchUpdate") : t("onMatchSkip")}
                    </span>
                    <span className="block text-base text-muted-foreground">
                      {choice === "update" ? t("onMatchUpdateHint") : t("onMatchSkipHint")}
                    </span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
          <label
            className={cn(
              "flex min-h-12 cursor-pointer items-start gap-3 rounded-xl border p-3.5 md:col-span-2",
              importMode === "enrich"
                ? "border-sky-400 bg-sky-50/70 dark:border-sky-700 dark:bg-sky-950/40"
                : "border-border bg-card",
            )}
          >
            <input
              type="checkbox"
              checked={importMode === "enrich"}
              onChange={(e) => {
                const nextMode: RegistrationImportMode = e.target.checked ? "enrich" : "import";
                setImportMode(nextMode);
                resetPreviewState();
                setSavedResult(null);
              }}
              className="mt-1 h-5 w-5 shrink-0"
            />
            <span className="min-w-0">
              <span className="flex flex-wrap items-center gap-2">
                <span className="text-base font-semibold text-foreground">
                  {t("enrichModeLabel")}
                </span>
                {importMode === "enrich" && (
                  <span className="inline-flex rounded-full bg-sky-100 px-2.5 py-0.5 text-sm font-bold text-sky-900 dark:bg-sky-900/60 dark:text-sky-100">
                    {t("enrichModeBadge")}
                  </span>
                )}
              </span>
              <span className="block text-base text-muted-foreground">
                {t("enrichModeHint")}
              </span>
            </span>
          </label>
        </div>

        <label
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            const dropped = e.dataTransfer.files?.[0] ?? null;
            handleSelectedFile(dropped);
          }}
          className={cn(
            "flex min-h-28 cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-5 text-center transition-colors focus-within:ring-2 focus-within:ring-primary focus-within:ring-offset-2",
            isDragging ? "border-primary bg-primary/5" : "border-border hover:border-primary",
          )}
        >
          <Upload className="h-6 w-6 text-primary" aria-hidden="true" />
          <span className="text-base font-bold text-foreground">
            {file ? file.name : t("chooseFile")}
          </span>
          <span className="text-base text-muted-foreground">
            {file ? t("changeFile") : t("dropHint")}
          </span>
          <span className="text-base text-muted-foreground">{t("fileHint")}</span>
          <input
            ref={fileInputRef}
            type="file"
            accept=".xlsx,.csv"
            className="sr-only"
            onChange={(e) => handleSelectedFile(e.target.files?.[0] ?? null)}
          />
        </label>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={!file || previewing || committing}
            onClick={() => file && void runPreview(file, moduleId, onMatch)}
            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground disabled:opacity-50"
          >
            <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
            {previewing ? t("previewing") : t("previewButton")}
          </button>
          {file && (
            <button
              type="button"
              disabled={previewing || committing}
              onClick={handleReset}
              className="inline-flex min-h-12 items-center justify-center rounded-xl border border-border bg-card px-4 text-base font-semibold hover:bg-muted disabled:opacity-50"
            >
              {t("changeFile")}
            </button>
          )}
        </div>

        {error && !previewStale && (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-xl border border-rose-300 bg-rose-50 p-3 text-base font-medium text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100"
          >
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{error}</span>
          </p>
        )}
      </StepCard>

      {/* Step 3 — Review Preview */}
      {preview && !savedResult && (
        <StepCard step={3} title={t("step3Title")} hint={t("step3Hint")}>
          {previewStale && error && (
            <p
              role="alert"
              className="flex items-start gap-2 rounded-xl border border-rose-300 bg-rose-50 p-3 text-base font-medium text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100"
            >
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{error}</span>
            </p>
          )}
          {/* Summary pills */}
          <div className="flex flex-wrap gap-2">
            {importMode === "enrich" && (
              <>
                <span className="inline-flex min-h-10 items-center rounded-full bg-sky-100 px-3.5 py-1 text-base font-bold text-sky-900 tabular-nums dark:bg-sky-950/60 dark:text-sky-200">
                  {t("enrichModeBadge")}
                </span>
                <span className="inline-flex min-h-10 items-center rounded-full bg-emerald-100 px-3.5 py-1 text-base font-semibold text-emerald-900 tabular-nums dark:bg-emerald-950/60 dark:text-emerald-200">
                  {t("enrichUpdatedCount", { count: enrichUpdateCount })}
                </span>
                {enrichUnmatchedCount > 0 && (
                  <span className="inline-flex min-h-10 items-center rounded-full bg-stone-200 px-3.5 py-1 text-base font-semibold text-stone-900 tabular-nums dark:bg-stone-800 dark:text-stone-100">
                    {t("enrichUnmatched")} ({enrichUnmatchedCount})
                  </span>
                )}
                {enrichAmbiguousCount > 0 && (
                  <span className="inline-flex min-h-10 items-center rounded-full bg-amber-100 px-3.5 py-1 text-base font-semibold text-amber-950 tabular-nums dark:bg-amber-950/60 dark:text-amber-100">
                    {t("enrichAmbiguous")} ({enrichAmbiguousCount})
                  </span>
                )}
              </>
            )}
            {summaryItems.map((item) => (
              <span
                key={item.key}
                className={cn(
                  "inline-flex min-h-10 items-center rounded-full px-3.5 py-1 text-base font-semibold tabular-nums",
                  PILL_TONES[item.tone],
                )}
              >
                {t(`summary.${item.key}`, { count: item.value })}
              </span>
            ))}
          </div>

          {/* Ignored sensitive / unknown / tick / matched column notices */}
          {preview.columns.ignored_sensitive.length > 0 && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-3.5 text-base text-amber-950 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-100">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <p>
                {t("ignoredSensitiveNotice", {
                  columns: preview.columns.ignored_sensitive.join(", "),
                })}
              </p>
            </div>
          )}

          {preview.columns.unknown.length > 0 && (
            <div className="flex items-start gap-2.5 rounded-xl border border-sky-200 bg-sky-50 p-3.5 text-base text-sky-950 dark:border-sky-800 dark:bg-sky-950/40 dark:text-sky-100">
              <Info className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <p>{t("unknownColumnsNotice", { columns: preview.columns.unknown.join(", ") })}</p>
            </div>
          )}

          {preview.columns.tick_formats.length > 0 && (
            <p className="text-base text-muted-foreground">
              {t("tickFormatsNotice", {
                columns: preview.columns.tick_formats.map(formatTickFormat).join(", "),
              })}
            </p>
          )}

          {preview.columns.matched.length > 0 && (
            <p className="text-base text-muted-foreground">
              {t("matchedColumnsLabel", {
                columns: preview.columns.matched.map(formatMatchedField).join(", "),
              })}
            </p>
          )}

          {/* Additive-only reassurance */}
          <div className="flex items-start gap-2.5 rounded-xl border border-emerald-200 bg-emerald-50/70 p-3.5 text-base text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-100">
            <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" aria-hidden="true" />
            <p>{t("additiveOnlyNote")}</p>
          </div>

          {/* Missing categories card */}
          {activeMissingCategories.length > 0 && (
            <div className="space-y-3 rounded-xl border border-amber-300 bg-amber-50/80 p-4 dark:border-amber-800 dark:bg-amber-950/40">
              <div className="space-y-1">
                <h4 className="font-heading text-base font-bold text-amber-950 dark:text-amber-100">
                  {t("missingCategoriesTitle")}
                </h4>
                <p className="text-base text-amber-900 dark:text-amber-200">
                  {t("missingCategoriesHint")}
                </p>
              </div>
              <ul className="space-y-2">
                {activeMissingCategories.map((mc) => {
                  const proposed =
                    locale === "hi" && mc.proposed_name_hi ? mc.proposed_name_hi : mc.proposed_name;
                  return (
                    <li
                      key={mc.key}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-200 bg-card px-3 py-2.5 text-base dark:border-amber-800"
                    >
                      <span className="font-semibold">
                        {mc.module_name} · {proposed}
                      </span>
                      <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-semibold text-amber-950 dark:bg-amber-900/50 dark:text-amber-100">
                        {t("missingCategoryRowCount", { count: mc.row_count })}
                      </span>
                    </li>
                  );
                })}
              </ul>
              <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-amber-300 bg-card px-3 py-2 text-base font-semibold">
                <input
                  type="checkbox"
                  checked={createMissingCategories}
                  onChange={(e) => setCreateMissingCategories(e.target.checked)}
                  className="h-5 w-5 shrink-0"
                />
                <span>
                  {t("createMissingCategoriesLabel", { count: activeMissingCategories.length })}
                </span>
              </label>
              {unconfirmedMissingCategories && (
                <p className="text-base font-medium text-amber-950 dark:text-amber-100">
                  {t("missingCategoriesRequiredHint")}
                </p>
              )}
            </div>
          )}

          {/* Spec 033: rows left out by themselves */}
          {(heldNow > 0 || skipRowKeys.length > 0) && file && (
            <div
              role="status"
              data-testid="left-out"
              className="space-y-3 rounded-xl border border-amber-400 bg-amber-50 p-4 text-base text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
            >
              <p className="font-bold">{t("leftOutTitle", { count: skipRowKeys.length })}</p>
              {heldNow > 0 && <p>{t("leftOutHint")}</p>}
              {leftOutButton({ file, reasons: leftOutReasons() })}
            </div>
          )}

          {/* Cap warning banner */}
          {hasUnskippedCapWarning && (
            <div className="space-y-3 rounded-xl border border-amber-400 bg-amber-50 p-4 dark:border-amber-700 dark:bg-amber-950/40">
              <div className="flex items-start gap-2.5">
                <AlertTriangle
                  className="mt-0.5 h-5 w-5 shrink-0 text-amber-600"
                  aria-hidden="true"
                />
                <div className="space-y-1">
                  <h4 className="font-heading text-base font-bold text-amber-950 dark:text-amber-100">
                    {t("capWarningTitle")}
                  </h4>
                  <p className="text-base text-amber-900 dark:text-amber-200">
                    {t("capWarningHint")}
                  </p>
                </div>
              </div>
              <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border border-amber-300 bg-card px-3 py-2 text-base font-semibold">
                <input
                  type="checkbox"
                  checked={overrideCap}
                  onChange={(e) => setOverrideCap(e.target.checked)}
                  className="h-5 w-5 shrink-0"
                />
                <span>{t("overrideCapLabel")}</span>
              </label>
              {unconfirmedCapOverride && (
                <p className="text-base font-medium text-amber-950 dark:text-amber-100">
                  {t("capOverrideRequiredHint")}
                </p>
              )}
            </div>
          )}

          {/* Filter toggle */}
          {issueRowsCount > 0 && (
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                aria-pressed={!showIssuesOnly}
                onClick={() => setShowIssuesOnly(false)}
                className={cn(
                  "min-h-12 rounded-full px-4 text-base font-semibold",
                  !showIssuesOnly
                    ? "bg-foreground text-background"
                    : "border border-border bg-card hover:border-primary",
                )}
              >
                {t("showAllRows", { count: preview.rows.length })}
              </button>
              <button
                type="button"
                aria-pressed={showIssuesOnly}
                onClick={() => setShowIssuesOnly(true)}
                className={cn(
                  "min-h-12 rounded-full px-4 text-base font-semibold",
                  showIssuesOnly
                    ? "bg-amber-600 text-white"
                    : "border border-border bg-card hover:border-primary",
                )}
              >
                {t("showIssuesOnly", { count: issueRowsCount })}
              </button>
            </div>
          )}

          {visibleRows.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border p-5 text-center text-base text-muted-foreground">
              {t("emptyPreviewRows")}
            </p>
          ) : (
            <>
              {/* Desktop Table */}
              <div className="hidden overflow-x-auto rounded-xl border border-border lg:block">
                <table className="w-full border-collapse text-left text-base">
                  <thead className="border-b border-border bg-muted/50">
                    <tr>
                      <th className="px-3 py-3 font-bold">{t("cols.row")}</th>
                      <th className="px-3 py-3 font-bold">{t("cols.player")}</th>
                      <th className="px-3 py-3 font-bold">{t("cols.activityCategory")}</th>
                      <th className="px-3 py-3 font-bold">{t("cols.action")}</th>
                      <th className="px-3 py-3 font-bold">{t("cols.checks")}</th>
                      <th className="px-3 py-3 font-bold">{t("cols.include")}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-card">
                    {visibleRows.map((row) => {
                      const skipped = skipSet.has(row.row_key);
                      return (
                        <tr
                          key={row.row_key}
                          className={cn(skipped && "bg-muted/30 opacity-65")}
                        >
                          <td className="px-3 py-3 align-top text-sm font-semibold tabular-nums text-muted-foreground">
                            {t("rowNumber", { row: row.source_row })}
                          </td>
                          <td className="px-3 py-3 align-top">
                            <p className="font-bold text-foreground">{row.player_name || "—"}</p>
                            {row.partner_name && (
                              <p className="text-base text-muted-foreground">
                                {t("partnerLabel", { name: row.partner_name })}
                              </p>
                            )}
                            <div className="mt-1 flex flex-wrap gap-1.5">
                              {row.split_from && (
                                <span className="inline-flex rounded-full bg-violet-100 px-2.5 py-0.5 text-sm font-semibold text-violet-900 dark:bg-violet-950/60 dark:text-violet-200">
                                  {t("splitFrom", { source: row.split_from })}
                                </span>
                              )}
                              {row.parsed_age !== null && (
                                <span className="inline-flex rounded-full bg-muted px-2 py-0.5 text-sm text-muted-foreground">
                                  {t("ageLabel", { age: row.parsed_age })}
                                </span>
                              )}
                              {row.parsed_dob && (
                                <span className="inline-flex rounded-full bg-muted px-2 py-0.5 text-sm text-muted-foreground">
                                  {t("dobLabel", { dob: dateInWords(row.parsed_dob, locale) })}
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="px-3 py-3 align-top">
                            <p className="font-semibold">{row.activity_name || "—"}</p>
                            <p className="text-base text-muted-foreground">
                              {row.category_name || "—"}
                            </p>
                          </td>
                          <td className="px-3 py-3 align-top">
                            <div className="flex flex-col items-start gap-1">
                              <span
                                className={cn(
                                  "inline-flex rounded-full px-2.5 py-0.5 text-sm font-bold",
                                  actionBadgeClass(rowActionValue(row)),
                                )}
                              >
                                {t("registrationActionLabel")}:{" "}
                                {actionLabel(rowActionValue(row))}
                              </span>
                              {rowActionValue(row) !== "unmatched" &&
                                rowActionValue(row) !== "ambiguous" && (
                                  <span className="text-base text-muted-foreground">
                                    {t("memberActionLabel")}:{" "}
                                    {actionLabel(row.member_action, "member")}
                                  </span>
                                )}
                              {skipped && (
                                <span className="inline-flex rounded-full bg-stone-200 px-2.5 py-0.5 text-sm font-semibold text-stone-800 dark:bg-stone-800 dark:text-stone-200">
                                  {heldTexts.has(row.row_key) ? t("heldBadge") : t("skippedBadge")}
                                </span>
                              )}
                            </div>
                          </td>
                          <td className="px-3 py-3 align-top">
                            <div className="space-y-1.5">
                              {skipped && row.problems.length === 0 && heldTexts.has(row.row_key) && (
                                <p className="font-semibold">{heldTexts.get(row.row_key)}</p>
                              )}
                              {row.problems.map((p, idx) => (
                                <p
                                  key={`p-${idx}`}
                                  className="rounded-lg bg-rose-100 px-2.5 py-1 text-base font-bold text-rose-900 dark:bg-rose-950/60 dark:text-rose-200"
                                >
                                  {problemText(p)}
                                </p>
                              ))}
                              {row.warnings.map((w, idx) => (
                                <p
                                  key={`w-${idx}`}
                                  className="rounded-lg bg-amber-100 px-2.5 py-1 text-base font-medium text-amber-950 dark:bg-amber-950/60 dark:text-amber-100"
                                >
                                  {warningText(w)}
                                </p>
                              ))}
                            </div>
                          </td>
                          <td className="px-3 py-3 align-top">
                            <button
                              type="button"
                              aria-pressed={skipped}
                              onClick={() => handleToggleSkip(row.row_key)}
                              className={cn(
                                "inline-flex min-h-12 min-w-24 items-center justify-center rounded-xl border px-3 text-base font-bold",
                                skipped
                                  ? "border-primary bg-primary/10 text-primary"
                                  : "border-border bg-background text-foreground hover:border-primary",
                              )}
                            >
                              {skipped ? t("keepRow") : t("skipRow")}
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Mobile Stacked Cards */}
              <ul className="space-y-3 lg:hidden">
                {visibleRows.map((row) => {
                  const skipped = skipSet.has(row.row_key);
                  return (
                    <li
                      key={row.row_key}
                      className={cn(
                        "space-y-3 rounded-xl border border-border bg-card p-4",
                        skipped && "bg-muted/30 opacity-70",
                      )}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-semibold tabular-nums text-muted-foreground">
                            {t("rowNumber", { row: row.source_row })}
                          </p>
                          <p className="text-base font-bold text-foreground">
                            {row.player_name || "—"}
                          </p>
                          {row.partner_name && (
                            <p className="text-base text-muted-foreground">
                              {t("partnerLabel", { name: row.partner_name })}
                            </p>
                          )}
                        </div>
                        <span
                          className={cn(
                            "inline-flex rounded-full px-3 py-1 text-sm font-bold",
                            actionBadgeClass(rowActionValue(row)),
                          )}
                        >
                          {actionLabel(rowActionValue(row))}
                        </span>
                      </div>

                      <div className="text-base">
                        <p className="font-semibold">{row.activity_name || "—"}</p>
                        <p className="text-muted-foreground">{row.category_name || "—"}</p>
                      </div>

                      <div className="flex flex-wrap gap-1.5">
                        {rowActionValue(row) !== "unmatched" &&
                          rowActionValue(row) !== "ambiguous" && (
                            <span className="inline-flex rounded-full bg-muted px-2.5 py-0.5 text-sm text-muted-foreground">
                              {t("memberActionLabel")}:{" "}
                              {actionLabel(row.member_action, "member")}
                            </span>
                          )}
                        {row.split_from && (
                          <span className="inline-flex rounded-full bg-violet-100 px-2.5 py-0.5 text-sm font-semibold text-violet-900 dark:bg-violet-950/60 dark:text-violet-200">
                            {t("splitFrom", { source: row.split_from })}
                          </span>
                        )}
                        {row.parsed_age !== null && (
                          <span className="inline-flex rounded-full bg-muted px-2.5 py-0.5 text-sm text-muted-foreground">
                            {t("ageLabel", { age: row.parsed_age })}
                          </span>
                        )}
                        {row.parsed_dob && (
                          <span className="inline-flex rounded-full bg-muted px-2.5 py-0.5 text-sm text-muted-foreground">
                            {t("dobLabel", { dob: dateInWords(row.parsed_dob, locale) })}
                          </span>
                        )}
                        {skipped && (
                          <span className="inline-flex rounded-full bg-stone-200 px-2.5 py-0.5 text-sm font-semibold text-stone-800 dark:bg-stone-800 dark:text-stone-200">
                            {heldTexts.has(row.row_key) ? t("heldBadge") : t("skippedBadge")}
                          </span>
                        )}
                      </div>

                      {skipped && row.problems.length === 0 && heldTexts.has(row.row_key) && (
                        <p className="text-base font-semibold">{heldTexts.get(row.row_key)}</p>
                      )}

                      {(row.problems.length > 0 || row.warnings.length > 0) && (
                        <div className="space-y-1.5">
                          {row.problems.map((p, idx) => (
                            <p
                              key={`mp-${idx}`}
                              className="rounded-lg bg-rose-100 px-3 py-2 text-base font-bold text-rose-900 dark:bg-rose-950/60 dark:text-rose-200"
                            >
                              {problemText(p)}
                            </p>
                          ))}
                          {row.warnings.map((w, idx) => (
                            <p
                              key={`mw-${idx}`}
                              className="rounded-lg bg-amber-100 px-3 py-2 text-base font-medium text-amber-950 dark:bg-amber-950/60 dark:text-amber-100"
                            >
                              {warningText(w)}
                            </p>
                          ))}
                        </div>
                      )}

                      <button
                        type="button"
                        aria-pressed={skipped}
                        onClick={() => handleToggleSkip(row.row_key)}
                        className={cn(
                          "inline-flex min-h-12 w-full items-center justify-center rounded-xl border px-4 text-base font-bold",
                          skipped
                            ? "border-primary bg-primary/10 text-primary"
                            : "border-border bg-background text-foreground hover:border-primary",
                        )}
                      >
                        {skipped ? t("keepRow") : t("skipRow")}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </StepCard>
      )}

      {/* Step 4 — Confirm Import */}
      {preview && !savedResult && (
        <StepCard step={4} title={t("step4Title")} hint={t("step4Hint")}>
          {unskippedProblems.length > 0 && (
            <p
              role="alert"
              className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-base font-semibold text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100"
            >
              {t("blockedByProblems", { count: unskippedProblems.length })}
            </p>
          )}
          <button
            type="button"
            disabled={!canCommit}
            onClick={() => void handleCommit()}
            className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-5 text-base font-bold text-white hover:bg-emerald-700 disabled:opacity-50 sm:w-auto"
          >
            <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />
            {committing
              ? t("importing")
              : nothingToImport
                ? t("nothingToImport")
                : importMode === "enrich"
                  ? t("enrichUpdatedCount", { count: enrichUpdateCount || importMemberChangeCount })
                  : importRegistrationCount > 0
                    ? t("confirmButton", { count: importRegistrationCount })
                    : t("confirmMembersOnlyButton", { count: importMemberChangeCount })}
          </button>
        </StepCard>
      )}

      {/* Saved Confirmation */}
      {savedResult && (
        <StepCard step={4} title={t("step4Title")} active>
          <div
            role="status"
            className="space-y-3 rounded-xl border border-emerald-300 bg-emerald-50 p-4 text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-100"
          >
            <p className="flex items-center gap-2 text-lg font-bold">
              <CheckCircle2 className="h-6 w-6 shrink-0 text-emerald-600" aria-hidden="true" />
              {savedMode === "enrich"
                ? t("enrichUpdatedCount", {
                    count:
                      savedResult.rows.filter(
                        (row) =>
                          row.registration_action === "update" || row.member_action === "update",
                      ).length ||
                      savedResult.counts.members_update ||
                      savedResult.counts.registrations_update,
                  })
                : savedResult.counts.registrations_new === 0 &&
                    savedResult.counts.registrations_update === 0 &&
                    savedResult.counts.members_new + savedResult.counts.members_update > 0
                  ? t("savedMembersBanner", {
                      count: savedResult.counts.members_new + savedResult.counts.members_update,
                    })
                  : t("savedBanner", {
                      created: savedResult.counts.registrations_new,
                      updated: savedResult.counts.registrations_update,
                    })}
            </p>
            {(savedResult.created_categories?.length ?? 0) > 0 && (
              <p className="text-base font-semibold">
                {t("savedCategoriesCreated", {
                  count: savedResult.created_categories!.length,
                })}
              </p>
            )}
            {savedCategories.length > 0 && (
              <div className="space-y-2 border-t border-emerald-200 pt-3 dark:border-emerald-800">
                <p className="text-base font-semibold">{t("savedCategoriesTitle")}</p>
                <div className="flex flex-wrap gap-2">
                  {savedCategories.map((cat) =>
                    onSelectCategory ? (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => onSelectCategory(cat.id, cat.moduleId)}
                        className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-emerald-300 bg-card px-4 text-base font-semibold text-foreground hover:border-primary"
                      >
                        <ExternalLink className="h-4 w-4 shrink-0" aria-hidden="true" />
                        <span>
                          {cat.label} · {t("openCategory")}
                        </span>
                      </button>
                    ) : (
                      <Link
                        key={cat.id}
                        href={`/work/events/${encodeURIComponent(festivalSlug)}?tab=lists#category-${cat.id}`}
                        className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-emerald-300 bg-card px-4 text-base font-semibold text-foreground hover:border-primary"
                      >
                        <ExternalLink className="h-4 w-4 shrink-0" aria-hidden="true" />
                        <span>
                          {cat.label} · {t("openCategory")}
                        </span>
                      </Link>
                    ),
                  )}
                </div>
              </div>
            )}
          </div>
          {leftOut && (
            <div className="space-y-3 rounded-xl border border-amber-400 bg-amber-50 p-4 text-base text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100">
              <p className="font-bold">{t("leftOutSaved")}</p>
              {leftOutButton(leftOut)}
            </div>
          )}
          <Link
            href={`/work/events/${encodeURIComponent(festivalSlug)}/people`}
            className="inline-flex min-h-12 items-center rounded-xl border border-border bg-card px-5 text-base font-semibold hover:border-primary"
          >
            {t("checkPeople")}
          </Link>
          <button
            type="button"
            onClick={handleReset}
            className="inline-flex min-h-12 items-center justify-center rounded-xl border border-border bg-card px-5 text-base font-semibold hover:border-primary"
          >
            {t("savedResetButton")}
          </button>
        </StepCard>
      )}

      <PastImports slug={festivalSlug} refreshKey={savedResult} onUndone={onImported} />
    </div>
  );
}

const PILL_TONES = {
  stone: "bg-muted text-foreground",
  emerald: "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200",
  sky: "bg-sky-100 text-sky-900 dark:bg-sky-950/60 dark:text-sky-200",
  amber: "bg-amber-100 text-amber-950 dark:bg-amber-950/60 dark:text-amber-100",
  violet: "bg-violet-100 text-violet-900 dark:bg-violet-950/60 dark:text-violet-200",
  rose: "bg-rose-100 text-rose-900 dark:bg-rose-950/60 dark:text-rose-200",
};
