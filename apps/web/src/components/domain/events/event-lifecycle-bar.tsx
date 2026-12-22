"use client";

import {
  AlertTriangle,
  ArrowRight,
  Check,
  Copy,
  Download,
  FileSpreadsheet,
  GitBranch,
  Loader2,
  Lock,
  Unlock,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { useSync } from "@/components/domain/sync-provider";
import { fetchVerificationSummary } from "@/lib/events/intake-api";
import {
  downloadRegistrationsExcel,
  downloadRegistrationTemplate,
  setFestivalRegistrationState,
  type ExcelDownloadResult,
} from "@/lib/events/ops-api";
import { localDb } from "@/lib/offline/db";
import { enqueueFestivalUpdate } from "@/lib/offline/sync-client";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

const STAGES = [
  "DRAFT",
  "OPEN_FOR_REGISTRATION",
  "REGISTRATION_CLOSED",
  "LIVE",
  "COMPLETED",
] as const;

type StageKey = (typeof STAGES)[number];

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export interface EventLifecycleBarProps {
  festival: {
    id: string;
    slug?: string;
    status?: string;
    is_published?: boolean;
    public_intake_open?: boolean;
    version?: number;
    max_sports_per_person?: number | null;
    max_cultural_per_person?: number | null;
    max_total_per_person?: number | null;
  };
  waitingCount?: number;
  unpairedCount?: number;
  onChanged: (message: string | null, error?: string | null) => void | Promise<void>;
  onJumpTab: (tab: "requests" | "brackets") => void;
}

function resolveStageIndex(festival: EventLifecycleBarProps["festival"]): number {
  const status = (festival.status ?? "").toUpperCase();
  const idx = STAGES.indexOf(status as StageKey);
  if (idx >= 0) return idx;
  if (festival.public_intake_open) return 1;
  return festival.is_published ? 1 : 0;
}

/**
 * Spec 024 (T020): Unified 5-stage Event Lifecycle Bar with single prominent
 * Open / Close / Reopen Registration button, accessible pre-close confirm modal,
 * copyable /register link preserving /hi prefix, offline outbox fallback, and
 * Next step: Create Brackets callout.
 */
export function EventLifecycleBar({
  festival,
  waitingCount = 0,
  unpairedCount = 0,
  onChanged,
  onJumpTab,
}: EventLifecycleBarProps) {
  const t = useTranslations("lifecycle");
  const tRegExcel = useTranslations("registrationExcel");
  const locale = useLocale();
  const { isOnline, refreshLocalState } = useSync();

  const slug = festival.slug ?? "";
  const localePrefix = locale === "hi" ? "/hi" : "";
  const status = (festival.status ?? "DRAFT").toUpperCase();
  const isOpen = Boolean(festival.public_intake_open) || status === "OPEN_FOR_REGISTRATION";
  const isClosed = status === "REGISTRATION_CLOSED" && !festival.public_intake_open;
  const stageIdx = resolveStageIndex(festival);

  const [busy, setBusy] = useState(false);
  const [downloadBusy, setDownloadBusy] = useState<"template" | "public" | "staff" | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [downloadNotice, setDownloadNotice] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [closeModalOpen, setCloseModalOpen] = useState(false);
  const [modalWaiting, setModalWaiting] = useState(waitingCount);
  const [modalUnpaired, setModalUnpaired] = useState(unpairedCount);
  const [countsLoading, setCountsLoading] = useState(false);
  const modalRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setModalWaiting(waitingCount);
  }, [waitingCount]);

  useEffect(() => {
    setModalUnpaired(unpairedCount);
  }, [unpairedCount]);

  useEffect(() => {
    if (!closeModalOpen) return;
    const prevFocused =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const raf = window.requestAnimationFrame(() => {
      const target = modalRef.current;
      if (!target) return;
      const focusables = Array.from(target.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));
      if (focusables.length > 0) focusables[0].focus();
      else target.focus();
    });
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setCloseModalOpen(false);
        return;
      }
      if (e.key !== "Tab") return;
      const target = modalRef.current;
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
  }, [closeModalOpen]);

  const registerPath = `${localePrefix}/events/${slug}/register`;

  const copyRegisterLink = async () => {
    if (!slug) return;
    const url = typeof window !== "undefined" ? `${window.location.origin}${registerPath}` : registerPath;
    setCopyFailed(false);
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
      setCopyFailed(true);
      setTimeout(() => setCopyFailed(false), 3000);
    }
  };

  const loadOfflineCounts = async () => {
    try {
      const localRequests = await localDb.registration_requests
        .where("festival_id")
        .equals(festival.id)
        .toArray();
      if (localRequests.length > 0) {
        setModalWaiting(localRequests.filter((r) => r.status === "WAITING").length);
      }
      const localModules = await localDb.modules
        .where("festival_id")
        .equals(festival.id)
        .toArray();
      if (localModules.length > 0) {
        const modIds = localModules.map((m) => m.id);
        const localCategories = await localDb.categories
          .where("module_id")
          .anyOf(modIds)
          .toArray();
        if (localCategories.length > 0) {
          const catIds = localCategories.map((c) => c.id);
          const localRegs = await localDb.registrations
            .where("category_id")
            .anyOf(catIds)
            .toArray();
          setModalUnpaired(
            localRegs.filter(
              (r) =>
                Boolean(r.needs_partner) &&
                (r.status === "REGISTERED" || r.status === "CHECKED_IN"),
            ).length,
          );
        }
      }
    } catch {
      // Keep prop counts when Dexie is unavailable.
    }
  };

  const openCloseModal = () => {
    setModalWaiting(waitingCount);
    setModalUnpaired(unpairedCount);
    setCloseModalOpen(true);
    if (isOnline && slug) {
      setCountsLoading(true);
      fetchVerificationSummary(slug)
        .then((res) => {
          if (res.ok && res.data) {
            setModalWaiting(res.data.counts.waiting_requests);
            setModalUnpaired(res.data.counts.unpaired_doubles);
          } else {
            return loadOfflineCounts();
          }
        })
        .catch(() => loadOfflineCounts())
        .finally(() => setCountsLoading(false));
      return;
    }
    void loadOfflineCounts();
  };

  const runTransition = async (action: "open" | "close") => {
    if (!slug) return;
    setBusy(true);
    setCloseModalOpen(false);
    const nextStatus = action === "open" ? "OPEN_FOR_REGISTRATION" : "REGISTRATION_CLOSED";
    const nextPublicOpen = action === "open";

    if (!isOnline) {
      try {
        const existingLocal = await localDb.festivals.get(festival.id).catch(() => undefined);
        if (!existingLocal) {
          await localDb.festivals.put({
            id: festival.id,
            slug,
            title: "",
            is_published: Boolean(festival.is_published),
            status: festival.status ?? "DRAFT",
            public_intake_open: Boolean(festival.public_intake_open),
            max_sports_per_person: festival.max_sports_per_person ?? null,
            max_cultural_per_person: festival.max_cultural_per_person ?? null,
            max_total_per_person: festival.max_total_per_person ?? null,
            version: festival.version ?? 0,
            updated_at: new Date().toISOString(),
          });
        }
        await enqueueFestivalUpdate({
          festivalId: festival.id,
          baseVersion: existingLocal?.version ?? festival.version ?? 0,
          payload: {
            status: nextStatus,
            public_intake_open: nextPublicOpen,
            ...(action === "open" && !festival.is_published ? { is_published: true } : {}),
          },
          summary: `${action} registration`,
        });
        await refreshLocalState();
        await onChanged(t("queuedOffline"));
      } catch {
        await onChanged(null, t("actionFailed"));
      } finally {
        setBusy(false);
      }
      return;
    }

    try {
      const res = await setFestivalRegistrationState(slug, action, true);
      if (!res.ok || !res.data) {
        const games = Array.isArray(res.errorBody?.games) ? res.errorBody.games : [];
        const names = games
          .map((g: { name?: string; name_hi?: string }) => pick(locale, g.name, g.name_hi))
          .filter(Boolean)
          .join(", ");
        await onChanged(
          null,
          res.errorBody?.code === "not_ready_to_open"
            ? names
              ? t("notReadyGames", { games: names })
              : t("notReady")
            : t("actionFailed"),
        );
        return;
      }
      await onChanged(action === "open" ? t("openedNotice") : t("closedNotice"));
    } catch {
      await onChanged(null, t("actionFailed"));
    } finally {
      setBusy(false);
    }
  };

  const mapDownloadError = (res: ExcelDownloadResult): string => {
    if (res.errorKind === "unauthorized" || res.status === 401) {
      return tRegExcel("downloadUnauthorized");
    }
    if (res.errorKind === "forbidden" || res.status === 403) {
      return tRegExcel("downloadForbidden");
    }
    return tRegExcel("downloadFailed");
  };

  const handleDownload = async (kind: "template" | "public" | "staff") => {
    if (!slug) return;
    setDownloadBusy(kind);
    setDownloadError(null);
    setDownloadNotice(null);
    try {
      const res =
        kind === "template"
          ? await downloadRegistrationTemplate(slug)
          : await downloadRegistrationsExcel(slug, kind);
      if (!res.ok) {
        setDownloadError(mapDownloadError(res));
        return;
      }
      setDownloadNotice(tRegExcel("downloadDone"));
    } catch {
      setDownloadError(tRegExcel("downloadFailed"));
    } finally {
      setDownloadBusy(null);
    }
  };

  const showOpenButton = !isOpen && (status === "DRAFT" || status === "REGISTRATION_CLOSED" || (!status && !isOpen));
  const showCloseButton = isOpen;

  return (
    <section
      aria-label={t("ariaLabel")}
      className="space-y-4 rounded-2xl border border-border bg-card p-4 sm:p-5 print:hidden"
    >
      {/* 5-stage progress strip */}
      <ol className="flex flex-wrap items-center gap-2">
        {STAGES.map((stage, idx) => {
          const isCurrent = idx === stageIdx;
          const isDone = idx < stageIdx;
          return (
            <li key={stage} className="flex items-center gap-2">
              <span
                aria-current={isCurrent ? "step" : undefined}
                className={cn(
                  "inline-flex min-h-9 items-center gap-1.5 rounded-full px-3 text-sm font-semibold",
                  isCurrent
                    ? "bg-primary text-primary-foreground shadow-xs"
                    : isDone
                      ? "bg-emerald-100 text-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-200"
                      : "bg-muted text-muted-foreground",
                )}
              >
                {isDone && <Check className="h-4 w-4 shrink-0" aria-hidden="true" />}
                {t(`stage.${stage}`)}
              </span>
              {idx < STAGES.length - 1 && (
                <ArrowRight
                  className="hidden h-4 w-4 shrink-0 text-muted-foreground sm:inline"
                  aria-hidden="true"
                />
              )}
            </li>
          );
        })}
      </ol>

      {/* Primary control row */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          {showOpenButton && (
            <button
              type="button"
              disabled={busy}
              onClick={() => void runTransition("open")}
              className={cn(
                "inline-flex min-h-12 items-center gap-2 rounded-xl px-5 text-base font-bold disabled:opacity-60",
                isClosed
                  ? "border border-border bg-background text-foreground hover:border-primary"
                  : "bg-emerald-600 text-white hover:bg-emerald-700",
              )}
            >
              <Unlock className="h-5 w-5 shrink-0" aria-hidden="true" />
              {busy
                ? t("updating")
                : isClosed
                  ? t("reopenRegistration")
                  : t("openRegistration")}
            </button>
          )}
          {showCloseButton && (
            <button
              type="button"
              disabled={busy}
              onClick={openCloseModal}
              className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-amber-600 px-5 text-base font-bold text-white hover:bg-amber-700 disabled:opacity-60"
            >
              <Lock className="h-5 w-5 shrink-0" aria-hidden="true" />
              {busy ? t("updating") : t("closeRegistration")}
            </button>
          )}
        </div>

        {/* Copyable /register link when open */}
        {festival.public_intake_open && slug && (
          <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2 rounded-xl border border-emerald-300 bg-emerald-50/70 px-3 py-2 dark:border-emerald-800 dark:bg-emerald-950/30">
            <span className="text-base font-semibold text-emerald-950 dark:text-emerald-100">
              {t("registerLinkLabel")}:
            </span>
            <code className="max-w-full break-all rounded bg-background px-2 py-1 text-base text-foreground">
              {registerPath}
            </code>
            <button
              type="button"
              onClick={() => void copyRegisterLink()}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-lg border border-border bg-background px-3 text-base font-semibold hover:border-primary"
            >
              {copied ? (
                <Check className="h-4 w-4 text-emerald-600" aria-hidden="true" />
              ) : (
                <Copy className="h-4 w-4" aria-hidden="true" />
              )}
              {copied ? t("copied") : t("copyLink")}
            </button>
            {copyFailed && (
              <p role="alert" className="w-full text-base font-medium text-rose-700 dark:text-rose-300">
                {t("copyFailed")}
              </p>
            )}
          </div>
        )}
      </div>

      {/* Spec 025 (T032, T058): Authenticated template & Excel export downloads */}
      {slug && (
        <div className="space-y-2 border-t border-border pt-3">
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
              {downloadBusy === "template"
                ? tRegExcel("downloading")
                : tRegExcel("downloadTemplate")}
            </button>
            <button
              type="button"
              disabled={downloadBusy !== null}
              onClick={() => void handleDownload("public")}
              className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
            >
              {downloadBusy === "public" ? (
                <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
              ) : (
                <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
              )}
              {downloadBusy === "public"
                ? tRegExcel("downloading")
                : tRegExcel("exportPublic")}
            </button>
            <button
              type="button"
              disabled={downloadBusy !== null}
              onClick={() => void handleDownload("staff")}
              className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-background px-4 text-base font-semibold hover:border-primary disabled:opacity-60"
            >
              {downloadBusy === "staff" ? (
                <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden="true" />
              ) : (
                <FileSpreadsheet className="h-4 w-4 shrink-0" aria-hidden="true" />
              )}
              {downloadBusy === "staff"
                ? tRegExcel("downloading")
                : tRegExcel("exportStaff")}
            </button>
          </div>
          {downloadError && (
            <p
              role="alert"
              className="flex items-start gap-2 rounded-xl border border-rose-300 bg-rose-50 px-3 py-2 text-base font-medium text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-100"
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
        </div>
      )}

      {/* Prominent Next step: Create Brackets callout when REGISTRATION_CLOSED */}
      {isClosed && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/40 bg-primary/5 p-4">
          <div className="min-w-0 flex-1 space-y-1">
            <p className="font-heading text-base font-bold text-foreground">
              {t("nextStepTitle")}
            </p>
            <p className="text-base text-muted-foreground">{t("nextStepBody")}</p>
          </div>
          <button
            type="button"
            onClick={() => onJumpTab("brackets")}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl bg-primary px-5 text-base font-bold text-primary-foreground"
          >
            <GitBranch className="h-5 w-5 shrink-0" aria-hidden="true" />
            {t("nextStepAction")}
          </button>
        </div>
      )}

      {/* Pre-close confirmation modal */}
      {closeModalOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="close-reg-modal-title"
          onClick={() => setCloseModalOpen(false)}
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
        >
          <div
            ref={modalRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-md space-y-4 rounded-2xl bg-card p-6 shadow-xl focus:outline-none"
          >
            <div className="flex items-start gap-3">
              <AlertTriangle
                className="mt-0.5 h-6 w-6 shrink-0 text-amber-600"
                aria-hidden="true"
              />
              <div className="space-y-1">
                <h3 id="close-reg-modal-title" className="font-heading text-xl font-bold">
                  {t("closeModalTitle")}
                </h3>
                <p className="text-base text-muted-foreground">{t("closeModalBody")}</p>
              </div>
            </div>

            <div className="space-y-2 rounded-xl border border-border bg-muted/40 p-4 text-base">
              <p className={cn("font-semibold", modalWaiting > 0 && "text-amber-800 dark:text-amber-200")}>
                {t("closeWaitingCount", { count: modalWaiting })}
                {countsLoading ? " …" : ""}
              </p>
              <p className={cn("font-semibold", modalUnpaired > 0 && "text-amber-800 dark:text-amber-200")}>
                {t("closeUnpairedCount", { count: modalUnpaired })}
              </p>
              {modalWaiting > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setCloseModalOpen(false);
                    onJumpTab("requests");
                  }}
                  className="mt-1 inline-flex min-h-12 items-center text-base font-bold text-primary underline"
                >
                  {t("reviewWaitingLink")}
                </button>
              )}
            </div>

            <div className="grid gap-2 sm:grid-cols-2">
              <button
                type="button"
                disabled={busy}
                onClick={() => void runTransition("close")}
                className="min-h-12 rounded-xl bg-amber-600 px-4 text-base font-bold text-white hover:bg-amber-700 disabled:opacity-60"
              >
                {t("confirmClose")}
              </button>
              <button
                type="button"
                onClick={() => setCloseModalOpen(false)}
                className="min-h-12 rounded-xl border border-border px-4 text-base font-semibold hover:bg-muted"
              >
                {t("cancel")}
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
