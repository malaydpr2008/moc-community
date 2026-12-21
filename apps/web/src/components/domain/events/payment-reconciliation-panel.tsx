"use client";

import {
  Ban,
  FileSpreadsheet,
  Lock,
  Printer,
  RefreshCw,
  Search,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { downloadPaymentReconciliationExcel } from "@/lib/events/ops-api";
import {
  fetchPaymentReconciliation,
  voidPaymentReceipt,
  type PaymentReceiptStaff,
  type PaymentReceiptStatusEnum,
  type PaymentReconciliationResponse,
} from "@/lib/events/sheet-api";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

import { useReplyError } from "./use-reply-error";

function formatInr(amount: number): string {
  const safe = Number.isFinite(amount) ? Math.max(0, Math.round(amount)) : 0;
  return `₹${safe.toLocaleString("en-IN")}`;
}

function formatDateTime(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusBadgeClasses(status: PaymentReceiptStatusEnum): string {
  return status === "VOIDED"
    ? "border-destructive/50 bg-destructive/10 text-base font-bold text-destructive"
    : "text-base";
}

function statusBadgeVariant(status: PaymentReceiptStatusEnum) {
  if (status === "VERIFIED") return "sports" as const;
  if (status === "VOIDED" || status === "REJECTED") return "outline" as const;
  return "preview" as const;
}

export interface RevokeReceiptModalProps {
  receipt: PaymentReceiptStaff | null;
  onClose: () => void;
  onRevoked: () => Promise<void> | void;
}

export function RevokeReceiptModal({
  receipt,
  onClose,
  onRevoked,
}: RevokeReceiptModalProps) {
  const t = useTranslations("paymentReconciliation");
  const replyError = useReplyError();
  const [reason, setReason] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const dialogRef = React.useRef<HTMLDivElement | null>(null);
  const busyRef = React.useRef(busy);
  const onCloseRef = React.useRef(onClose);

  React.useEffect(() => {
    busyRef.current = busy;
  }, [busy]);

  React.useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  const receiptId = receipt?.id ?? null;

  React.useEffect(() => {
    if (!receiptId) return;
    setReason("");
    setError(null);
    setBusy(false);

    const prevFocused =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    const raf = window.requestAnimationFrame(() => {
      const target = dialogRef.current;
      if (!target) return;
      const focusable = target.querySelector<HTMLElement>(
        "textarea, input, button:not([disabled])",
      );
      if (focusable) focusable.focus();
      else target.focus();
    });

    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busyRef.current) {
        onCloseRef.current();
        return;
      }
      if (e.key !== "Tab") return;
      const target = dialogRef.current;
      if (!target) return;
      const focusables = Array.from(
        target.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      );
      if (focusables.length === 0) {
        e.preventDefault();
        return;
      }
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey) {
        if (
          document.activeElement === first ||
          !target.contains(document.activeElement)
        ) {
          e.preventDefault();
          last.focus();
        }
      } else if (
        document.activeElement === last ||
        !target.contains(document.activeElement)
      ) {
        e.preventDefault();
        first.focus();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.cancelAnimationFrame(raf);
      window.removeEventListener("keydown", onKeyDown);
      if (prevFocused && prevFocused.isConnected) prevFocused.focus();
    };
  }, [receiptId]);

  if (!receipt) return null;

  const trimmed = reason.trim();
  const handleConfirm = async () => {
    if (busy) return;
    if (trimmed.length < 3 || trimmed.length > 300) {
      setError(t("revokeReasonLengthError"));
      return;
    }

    setBusy(true);
    setError(null);
    try {
      const res = await orOffline(
        voidPaymentReceipt(receipt.id, {
          void_reason: trimmed,
        }),
      );
      if (!res.ok) {
        const code = String(res.errorBody?.code ?? "");
        if (res.status === 403) {
          setError(t("revokeForbiddenError"));
        } else if (code === "invalid_void_reason") {
          setError(t("revokeReasonLengthError"));
        } else if (code === "receipt_not_verified") {
          setError(t("revokeNotVerifiedError"));
        } else {
          setError(replyError(res, t("revokeError")));
        }
        return;
      }
      await onRevoked();
      onClose();
    } catch {
      setError(t("revokeError"));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="revoke-receipt-modal-title"
      onClick={() => {
        if (!busy) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-lg space-y-4 rounded-2xl border border-destructive/40 bg-card p-5 shadow-2xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 space-y-1">
            <h2
              id="revoke-receipt-modal-title"
              className="flex items-center gap-2 font-heading text-xl font-bold text-destructive"
            >
              <Ban className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{t("revokeModalTitle")}</span>
            </h2>
            <p className="font-mono text-base font-bold text-foreground">
              {receipt.reference_code}
              {receipt.verified_amount !== null &&
              receipt.verified_amount !== undefined
                ? ` · ${formatInr(receipt.verified_amount)}`
                : ""}
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            disabled={busy}
            aria-label={t("closeModal")}
            onClick={onClose}
            className="min-h-12 min-w-12 p-0"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </Button>
        </div>

        <p className="text-base leading-relaxed text-muted-foreground">
          {t("revokeModalBody")}
        </p>

        <label className="block space-y-1.5">
          <span className="text-base font-semibold text-foreground">
            {t("revokeReasonLabel")}
          </span>
          <Textarea
            value={reason}
            onChange={(e) => {
              setReason(e.target.value);
              if (error) setError(null);
            }}
            maxLength={300}
            rows={3}
            placeholder={t("revokeReasonPlaceholder")}
            className="min-h-24 text-base"
          />
          <span className="block text-base text-muted-foreground tabular-nums">
            {t("revokeReasonCount", { count: trimmed.length })}
          </span>
        </label>

        {error ? (
          <div
            role="alert"
            className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive"
          >
            {error}
          </div>
        ) : null}

        <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
          <Button
            type="button"
            variant="outline"
            disabled={busy}
            onClick={onClose}
            className="min-h-12 text-base"
          >
            {t("cancelButton")}
          </Button>
          <Button
            type="button"
            disabled={busy}
            onClick={() => void handleConfirm()}
            className="min-h-12 bg-destructive text-base font-bold text-destructive-foreground hover:bg-destructive/90"
          >
            <Ban className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{busy ? t("revoking") : t("confirmRevokeButton")}</span>
          </Button>
        </div>
      </div>
    </div>
  );
}

export function PaymentReconciliationPanel({
  festivalSlug,
  refreshKey,
  onMutated,
}: {
  festivalSlug: string;
  refreshKey?: number;
  onMutated?: () => void;
}) {
  const t = useTranslations("paymentReconciliation");
  const replyError = useReplyError();
  const locale = useLocale();

  const [statusFilter, setStatusFilter] = React.useState<
    PaymentReceiptStatusEnum | "ALL"
  >("ALL");
  const [moduleFilter, setModuleFilter] = React.useState("");
  const [searchInput, setSearchInput] = React.useState("");
  const [debouncedQuery, setDebouncedQuery] = React.useState("");

  const [data, setData] = React.useState<PaymentReconciliationResponse | null>(
    null,
  );
  const [loading, setLoading] = React.useState(true);
  const [denied, setDenied] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [exportBusy, setExportBusy] = React.useState(false);
  const [exportNotice, setExportNotice] = React.useState<string | null>(null);
  const [exportError, setExportError] = React.useState<string | null>(null);
  const [revokeTarget, setRevokeTarget] =
    React.useState<PaymentReceiptStaff | null>(null);

  React.useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(searchInput.trim());
    }, 250);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  const loadData = React.useCallback(async () => {
    setLoading(true);
    setDenied(false);
    setError(null);
    try {
      const res = await orOffline(
        fetchPaymentReconciliation(festivalSlug, {
          status: statusFilter,
          module: moduleFilter || undefined,
          q: debouncedQuery || undefined,
        }),
      );
      if (res.status === 401 || res.status === 403) {
        setData(null);
        setDenied(true);
        return;
      }
      if (!res.ok || !res.data) {
        setError(replyError(res, t("loadError")));
        return;
      }
      setData(res.data);
    } catch {
      setError(t("loadError"));
    } finally {
      setLoading(false);
    }
  }, [festivalSlug, statusFilter, moduleFilter, debouncedQuery, t, replyError]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  const prevRefreshKeyRef = React.useRef(refreshKey);
  React.useEffect(() => {
    if (refreshKey === undefined || refreshKey === prevRefreshKeyRef.current) {
      prevRefreshKeyRef.current = refreshKey;
      return;
    }
    prevRefreshKeyRef.current = refreshKey;
    void loadData();
  }, [refreshKey, loadData]);

  const handleExport = async () => {
    if (exportBusy) return;
    setExportBusy(true);
    setExportNotice(null);
    setExportError(null);
    try {
      const res = await downloadPaymentReconciliationExcel(festivalSlug, {
        status: statusFilter,
        module: moduleFilter || undefined,
        q: debouncedQuery || undefined,
      });
      if (!res.ok) {
        if (res.status === 401 || res.status === 403) {
          setExportError(t("exportForbiddenError"));
        } else {
          setExportError(
            replyError(
              {
                status: res.status,
                error: res.error ?? null,
                errorBody: res.code ? { code: res.code } : null,
              },
              t("exportError"),
            ),
          );
        }
        return;
      }
      setExportNotice(t("exportDone"));
    } catch {
      setExportError(t("exportError"));
    } finally {
      setExportBusy(false);
    }
  };

  const handleRevoked = async () => {
    await loadData();
    onMutated?.();
  };

  if (denied) {
    return (
      <section
        role="alert"
        className="space-y-2 rounded-2xl border border-destructive/40 bg-card p-6 text-center"
      >
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
          <Lock className="h-6 w-6" aria-hidden="true" />
        </div>
        <h2 className="font-heading text-xl font-bold text-foreground">
          {t("accessDeniedTitle")}
        </h2>
        <p className="text-base text-muted-foreground">
          {t("accessDeniedBody")}
        </p>
      </section>
    );
  }

  const summary = data?.summary;
  const activities = data?.by_activity ?? [];
  const verifiers = data?.by_verifier ?? [];
  const receipts = data?.receipts ?? [];

  const statusLabel = (s: PaymentReceiptStatusEnum): string => {
    if (s === "VERIFIED") return t("statusVerified");
    if (s === "VOIDED") return t("statusVoided");
    if (s === "REJECTED") return t("statusRejected");
    return t("statusPending");
  };

  const statusOptions: Array<{
    key: PaymentReceiptStatusEnum | "ALL";
    label: string;
    count?: number;
  }> = [
    { key: "ALL", label: t("filterAll") },
    {
      key: "VERIFIED",
      label: t("statusVerified"),
      count: summary?.verified_receipts_count,
    },
    {
      key: "PENDING",
      label: t("statusPending"),
      count: summary?.pending_receipts_count,
    },
    {
      key: "REJECTED",
      label: t("statusRejected"),
      count: summary?.rejected_receipts_count,
    },
    {
      key: "VOIDED",
      label: t("statusVoided"),
      count: summary?.voided_receipts_count,
    },
  ];

  return (
    <section
      aria-label={t("title")}
      className="space-y-5 rounded-2xl border border-border bg-card p-4 sm:p-6"
    >
      {/* Header & actions */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0 space-y-1">
          <h2 className="font-heading text-xl font-extrabold text-foreground">
            {t("title")}
          </h2>
          <p className="text-base text-muted-foreground">{t("subtitle")}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            disabled={loading}
            onClick={() => void loadData()}
            className="min-h-12 text-base"
          >
            <RefreshCw
              className={cn("h-5 w-5 shrink-0", loading && "animate-spin")}
              aria-hidden="true"
            />
            <span>{t("refresh")}</span>
          </Button>

          <Link
            href={`/work/events/${festivalSlug}/print-receipts`}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-background px-4 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("batchPrintButton")}</span>
          </Link>

          <Button
            type="button"
            disabled={exportBusy}
            onClick={() => void handleExport()}
            className="min-h-12 text-base font-bold"
          >
            <FileSpreadsheet className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>
              {exportBusy ? t("exportDownloading") : t("exportButton")}
            </span>
          </Button>
        </div>
      </div>

      {exportNotice ? (
        <p
          role="status"
          className="rounded-xl border border-emerald-300 bg-emerald-50 p-3 text-base font-semibold text-emerald-900 dark:border-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200"
        >
          {exportNotice}
        </p>
      ) : null}
      {exportError ? (
        <p
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive"
        >
          {exportError}
        </p>
      ) : null}
      {error ? (
        <p
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive"
        >
          {error}
        </p>
      ) : null}

      {/* KPI Summary Cards */}
      {summary ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          <div className="rounded-xl border border-emerald-300 bg-emerald-50/70 p-4 dark:border-emerald-800 dark:bg-emerald-950/30">
            <p className="text-base font-semibold text-emerald-900 dark:text-emerald-200">
              {t("kpiVerifiedTotal")}
            </p>
            <p className="mt-1 font-mono text-2xl font-extrabold tabular-nums text-emerald-950 dark:text-emerald-100">
              {formatInr(summary.total_verified_amount)}
            </p>
            <p className="mt-1 text-base text-emerald-900/80 dark:text-emerald-200/80">
              {t("kpiVerifiedReceipts", {
                count: summary.verified_receipts_count,
              })}
            </p>
          </div>

          <div className="rounded-xl border border-border bg-background p-4">
            <p className="text-base font-semibold text-muted-foreground">
              {t("kpiExpectedTotal")}
            </p>
            <p className="mt-1 font-mono text-2xl font-extrabold tabular-nums text-foreground">
              {formatInr(summary.total_expected_fee)}
            </p>
            <p className="mt-1 text-base text-muted-foreground">
              {t("kpiUnitsBreakdown", {
                paid: summary.paid_units_count,
                pending: summary.pending_units_count,
                unpaid: summary.unpaid_units_count,
              })}
            </p>
          </div>

          <div className="rounded-xl border border-border bg-background p-4 sm:col-span-2 lg:col-span-1">
            <p className="text-base font-semibold text-muted-foreground">
              {t("kpiBalanceRemaining")}
            </p>
            <p className="mt-1 font-mono text-2xl font-extrabold tabular-nums text-foreground">
              {formatInr(summary.balance_remaining)}
            </p>
            <p className="mt-1 text-base text-muted-foreground">
              {t("kpiOtherReceipts", {
                pending: summary.pending_receipts_count,
                rejected: summary.rejected_receipts_count,
                voided: summary.voided_receipts_count,
              })}
            </p>
          </div>
        </div>
      ) : loading ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="h-28 animate-pulse rounded-xl bg-secondary/60" />
          <div className="h-28 animate-pulse rounded-xl bg-secondary/60" />
          <div className="h-28 animate-pulse rounded-xl bg-secondary/60" />
        </div>
      ) : null}

      {/* Per-Activity Breakdown */}
      <div className="space-y-3">
        <h3 className="font-heading text-lg font-bold text-foreground">
          {t("activityBreakdownTitle")}
        </h3>
        {activities.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border p-4 text-base text-muted-foreground">
            {t("noPaidActivities")}
          </p>
        ) : (
          <>
            {/* Mobile cards (< md) */}
            <ul className="space-y-2 md:hidden">
              {activities.map((row) => (
                <li
                  key={row.module_id}
                  className="space-y-2 rounded-xl border border-border bg-background p-4 text-base"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-foreground">
                      {pick(locale, row.module_name, row.module_name_hi)}
                    </span>
                    <Badge variant="outline" className="text-base tabular-nums">
                      {formatInr(row.entry_fee_amount)}
                    </Badge>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-base">
                    <div>
                      <span className="text-muted-foreground">
                        {t("colVerifiedTotal")}:{" "}
                      </span>
                      <span className="font-bold tabular-nums text-foreground">
                        {formatInr(row.verified_total)}
                      </span>
                    </div>
                    <div>
                      <span className="text-muted-foreground">
                        {t("colExpectedTotal")}:{" "}
                      </span>
                      <span className="font-semibold tabular-nums text-foreground">
                        {formatInr(row.expected_total)}
                      </span>
                    </div>
                  </div>
                  <p className="text-base text-muted-foreground">
                    {t("kpiUnitsBreakdown", {
                      paid: row.paid_units,
                      pending: row.pending_units,
                      unpaid: row.unpaid_units,
                    })}
                  </p>
                </li>
              ))}
            </ul>

            {/* Desktop table (>= md) */}
            <div className="hidden overflow-x-auto rounded-xl border border-border md:block">
              <table className="w-full border-collapse text-left text-base">
                <thead>
                  <tr className="border-b border-border bg-secondary/50">
                    <th className="px-3 py-2.5 font-bold">{t("colActivity")}</th>
                    <th className="px-3 py-2.5 text-right font-bold">
                      {t("colFee")}
                    </th>
                    <th className="px-3 py-2.5 text-right font-bold">
                      {t("colPaid")}
                    </th>
                    <th className="px-3 py-2.5 text-right font-bold">
                      {t("colPending")}
                    </th>
                    <th className="px-3 py-2.5 text-right font-bold">
                      {t("colUnpaid")}
                    </th>
                    <th className="px-3 py-2.5 text-right font-bold">
                      {t("colExpectedTotal")}
                    </th>
                    <th className="px-3 py-2.5 text-right font-bold">
                      {t("colVerifiedTotal")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {activities.map((row) => (
                    <tr
                      key={row.module_id}
                      className="border-b border-border last:border-b-0"
                    >
                      <td className="px-3 py-2.5 font-semibold text-foreground">
                        {pick(locale, row.module_name, row.module_name_hi)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {formatInr(row.entry_fee_amount)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {row.paid_units}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {row.pending_units}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {row.unpaid_units}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {formatInr(row.expected_total)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-bold tabular-nums text-foreground">
                        {formatInr(row.verified_total)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {/* Per-Verifier Breakdown */}
      <div className="space-y-3">
        <h3 className="font-heading text-lg font-bold text-foreground">
          {t("verifierBreakdownTitle")}
        </h3>
        {verifiers.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border p-4 text-base text-muted-foreground">
            {t("noVerifiersYet")}
          </p>
        ) : (
          <>
            <ul className="space-y-2 md:hidden">
              {verifiers.map((v, idx) => (
                <li
                  key={v.verifier_id ?? `anon-${idx}`}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-background p-4 text-base"
                >
                  <div className="min-w-0">
                    <p className="font-bold text-foreground">
                      {v.verifier_name || t("staffFallback")}
                    </p>
                    <p className="text-base text-muted-foreground">
                      {t("kpiVerifiedReceipts", { count: v.receipts_count })}
                    </p>
                  </div>
                  <span className="font-mono text-lg font-extrabold tabular-nums text-foreground">
                    {formatInr(v.total_verified_amount)}
                  </span>
                </li>
              ))}
            </ul>

            <div className="hidden overflow-x-auto rounded-xl border border-border md:block">
              <table className="w-full border-collapse text-left text-base">
                <thead>
                  <tr className="border-b border-border bg-secondary/50">
                    <th className="px-3 py-2.5 font-bold">{t("colVerifier")}</th>
                    <th className="px-3 py-2.5 text-right font-bold">
                      {t("colReceiptsCount")}
                    </th>
                    <th className="px-3 py-2.5 text-right font-bold">
                      {t("colVerifiedTotal")}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {verifiers.map((v, idx) => (
                    <tr
                      key={v.verifier_id ?? `anon-${idx}`}
                      className="border-b border-border last:border-b-0"
                    >
                      <td className="px-3 py-2.5 font-semibold text-foreground">
                        {v.verifier_name || t("staffFallback")}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums">
                        {v.receipts_count}
                      </td>
                      <td className="px-3 py-2.5 text-right font-bold tabular-nums text-foreground">
                        {formatInr(v.total_verified_amount)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {/* Searchable Receipt Ledger */}
      <div className="space-y-4">
        <h3 className="font-heading text-lg font-bold text-foreground">
          {t("ledgerTitle")}
        </h3>

        <div className="space-y-3 rounded-xl border border-border bg-background p-4">
          <div
            role="group"
            aria-label={t("statusFilterLabel")}
            className="flex flex-wrap gap-2"
          >
            {statusOptions.map((opt) => (
              <button
                key={opt.key}
                type="button"
                aria-pressed={statusFilter === opt.key}
                onClick={() => setStatusFilter(opt.key)}
                className={cn(
                  "inline-flex min-h-12 items-center gap-2 rounded-xl border px-3.5 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  statusFilter === opt.key
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-card text-foreground hover:bg-secondary",
                )}
              >
                <span>{opt.label}</span>
                {opt.count !== undefined ? (
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-base font-bold tabular-nums",
                      statusFilter === opt.key
                        ? "bg-primary-foreground/20 text-primary-foreground"
                        : "bg-secondary text-secondary-foreground",
                    )}
                  >
                    {opt.count}
                  </span>
                ) : null}
              </button>
            ))}
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1">
              <span className="text-base font-semibold text-foreground">
                {t("activityFilterLabel")}
              </span>
              <select
                value={moduleFilter}
                onChange={(e) => setModuleFilter(e.target.value)}
                className="flex min-h-12 w-full rounded-xl border border-input bg-card px-3 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <option value="">{t("allActivities")}</option>
                {activities.map((act) => (
                  <option key={act.module_id} value={act.module_id}>
                    {pick(locale, act.module_name, act.module_name_hi)}
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1">
              <span className="text-base font-semibold text-foreground">
                {t("searchLabel")}
              </span>
              <div className="relative">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-muted-foreground"
                  aria-hidden="true"
                />
                <Input
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder={t("searchPlaceholder")}
                  className="min-h-12 pl-10 text-base"
                />
              </div>
            </label>
          </div>
        </div>

        {loading && !data ? (
          <div className="space-y-3">
            <div className="h-32 animate-pulse rounded-xl bg-secondary/60" />
            <div className="h-32 animate-pulse rounded-xl bg-secondary/60" />
          </div>
        ) : receipts.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center">
            <p className="text-base font-semibold text-foreground">
              {t("ledgerEmptyTitle")}
            </p>
            <p className="mt-1 text-base text-muted-foreground">
              {t("ledgerEmptyBody")}
            </p>
          </div>
        ) : (
          <ul className="space-y-3">
            {receipts.map((item) => {
              const hasOfficial =
                item.status === "VERIFIED" || item.status === "VOIDED";
              const participantNames = Array.from(
                new Set(
                  item.targets
                    .map((target) =>
                      pick(locale, target.name, target.name_hi).trim(),
                    )
                    .filter(Boolean),
                ),
              );
              const villageNames = Array.from(
                new Set(
                  item.targets
                    .map((target) =>
                      pick(locale, target.village, target.village_hi).trim(),
                    )
                    .filter(Boolean),
                ),
              );
              const activityNames = Array.from(
                new Set(
                  item.targets
                    .map((target) =>
                      pick(
                        locale,
                        target.module_name,
                        target.module_name_hi,
                      ).trim(),
                    )
                    .filter(Boolean),
                ),
              );

              return (
                <li
                  key={item.id}
                  className={cn(
                    "space-y-3 rounded-xl border bg-background p-4 text-base",
                    item.status === "VOIDED"
                      ? "border-destructive/40"
                      : "border-border",
                  )}
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-base font-bold text-foreground">
                          {item.reference_code}
                        </span>
                        <Badge
                          variant={statusBadgeVariant(item.status)}
                          className={statusBadgeClasses(item.status)}
                        >
                          {statusLabel(item.status)}
                        </Badge>
                      </div>
                      <p className="text-base text-muted-foreground">
                        {formatDateTime(item.created_at, locale)}
                      </p>
                    </div>

                    <div className="text-left sm:text-right">
                      <p className="font-mono text-lg font-extrabold tabular-nums text-foreground">
                        {item.verified_amount !== null &&
                        item.verified_amount !== undefined
                          ? formatInr(item.verified_amount)
                          : formatInr(item.expected_total_fee)}
                      </p>
                      <p className="text-base text-muted-foreground tabular-nums">
                        {t("ledgerExpectedLabel", {
                          amount: formatInr(item.expected_total_fee),
                        })}
                      </p>
                    </div>
                  </div>

                  {participantNames.length > 0 ? (
                    <p className="break-words text-foreground">
                      <span className="font-semibold text-muted-foreground">
                        {t("ledgerParticipantsLabel")}:{" "}
                      </span>
                      <span>{participantNames.join(", ")}</span>
                      {villageNames.length > 0 ? (
                        <span className="text-muted-foreground">
                          {" "}
                          ({villageNames.join(", ")})
                        </span>
                      ) : null}
                    </p>
                  ) : null}

                  {activityNames.length > 0 ? (
                    <p className="break-words text-foreground">
                      <span className="font-semibold text-muted-foreground">
                        {t("colActivity")}:{" "}
                      </span>
                      <span>{activityNames.join(", ")}</span>
                    </p>
                  ) : null}

                  {item.transaction_note ? (
                    <p className="break-words text-muted-foreground">
                      <span className="font-semibold">
                        {t("ledgerNoteLabel")}:{" "}
                      </span>
                      <span className="text-foreground">
                        {item.transaction_note}
                      </span>
                    </p>
                  ) : null}

                  {item.reviewed_by_name || item.reviewed_at ? (
                    <p className="text-base text-muted-foreground">
                      {t("ledgerReviewedBy", {
                        reviewer: item.reviewed_by_name || t("staffFallback"),
                        time: formatDateTime(item.reviewed_at, locale),
                      })}
                    </p>
                  ) : null}

                  {item.status === "VOIDED" ? (
                    <div
                      role="status"
                      className="space-y-1 rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive"
                    >
                      <p className="flex items-center gap-2 font-bold">
                        <Ban className="h-5 w-5 shrink-0" aria-hidden="true" />
                        <span>{t("voidedBanner")}</span>
                      </p>
                      {item.void_reason ? (
                        <p className="break-words text-foreground">
                          <span className="font-semibold">
                            {t("revokeReasonLabel")}:{" "}
                          </span>
                          <span>{item.void_reason}</span>
                        </p>
                      ) : null}
                      {item.voided_by_name || item.voided_at ? (
                        <p className="text-foreground">
                          {t("ledgerVoidedBy", {
                            reviewer:
                              item.voided_by_name || t("staffFallback"),
                            time: formatDateTime(item.voided_at, locale),
                          })}
                        </p>
                      ) : null}
                    </div>
                  ) : null}

                  {hasOfficial ? (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Link
                        href={`/events/${festivalSlug}/receipts/${item.id}/print`}
                        className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-card px-4 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <Printer
                          className="h-5 w-5 shrink-0"
                          aria-hidden="true"
                        />
                        <span>{t("printReceiptButton")}</span>
                      </Link>

                      {item.status === "VERIFIED" ? (
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() => setRevokeTarget(item)}
                          className="min-h-12 border-destructive/50 text-base font-semibold text-destructive hover:bg-destructive/10"
                        >
                          <Ban
                            className="h-5 w-5 shrink-0"
                            aria-hidden="true"
                          />
                          <span>{t("revokeButton")}</span>
                        </Button>
                      ) : null}
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <RevokeReceiptModal
        receipt={revokeTarget}
        onClose={() => setRevokeTarget(null)}
        onRevoked={handleRevoked}
      />
    </section>
  );
}
