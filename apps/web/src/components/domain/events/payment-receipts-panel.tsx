"use client";

import {
  Ban,
  Check,
  IndianRupee,
  ImageOff,
  Phone,
  Printer,
  RefreshCw,
  Users,
  X,
  ZoomIn,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { RevokeReceiptModal } from "@/components/domain/events/payment-reconciliation-panel";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Link } from "@/i18n/routing";
import {
  approvePaymentReceipt,
  fetchFestivalPaymentReceipts,
  rejectPaymentReceipt,
  type PaymentReceiptStaff,
  type PaymentReceiptStatusEnum,
} from "@/lib/events/sheet-api";
import { orOffline } from "@/lib/connection";
import { pick } from "@/lib/pick";
import { mediaPath } from "@/lib/site/shared";
import { cn } from "@/lib/utils";

function parseEnteredAmount(amountText: string): number | null {
  const cleaned = amountText.replace(/[₹,\s]/g, "").trim();
  if (!cleaned || !/^\d+(\.\d+)?$/.test(cleaned)) return null;
  const parsed = Number(cleaned);
  return Number.isFinite(parsed) ? parsed : null;
}

function formatDateTime(iso: string | null | undefined, locale: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(locale === "hi" ? "hi-IN" : "en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function PaymentReceiptsPanel({
  festivalSlug,
  canManageFestival = false,
  refreshKey,
  onCountsChange,
  onMutated,
}: {
  festivalSlug: string;
  canManageFestival?: boolean;
  refreshKey?: number;
  onCountsChange?: (counts: {
    pending: number;
    verified: number;
    rejected: number;
    voided?: number;
  }) => void;
  onMutated?: () => void;
}) {
  const t = useTranslations("paymentReceiptsInbox");
  const replyError = useReplyError();
  const locale = useLocale();

  const onCountsChangeRef = React.useRef(onCountsChange);
  React.useEffect(() => {
    onCountsChangeRef.current = onCountsChange;
  }, [onCountsChange]);

  const [statusFilter, setStatusFilter] =
    React.useState<PaymentReceiptStatusEnum>("PENDING");
  const [items, setItems] = React.useState<PaymentReceiptStaff[]>([]);
  const [counts, setCounts] = React.useState({
    pending: 0,
    verified: 0,
    rejected: 0,
    voided: 0,
  });
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);

  const [reviewNotes, setReviewNotes] = React.useState<Record<string, string>>({});
  const [verifiedAmounts, setVerifiedAmounts] = React.useState<Record<string, string>>({});
  const [busyId, setBusyId] = React.useState<string | null>(null);
  const [cardErrors, setCardErrors] = React.useState<Record<string, string>>({});
  const [brokenImages, setBrokenImages] = React.useState<Record<string, boolean>>({});
  const [zoomedItem, setZoomedItem] = React.useState<{
    src: string;
    refCode: string;
  } | null>(null);
  const [revokeTarget, setRevokeTarget] =
    React.useState<PaymentReceiptStaff | null>(null);
  const lightboxRef = React.useRef<HTMLDivElement | null>(null);
  const lightboxTriggerRef = React.useRef<HTMLButtonElement | null>(null);

  const loadReceipts = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await orOffline(
        fetchFestivalPaymentReceipts(festivalSlug, { status: statusFilter }),
      );
      if (!res.ok || !res.data) {
        setError(replyError(res, t("loadError")));
        return;
      }
      setItems(res.data.results);
      setCounts({
        pending: res.data.counts.pending,
        verified: res.data.counts.verified,
        rejected: res.data.counts.rejected,
        voided: res.data.counts.voided ?? 0,
      });
      setBrokenImages({});
      onCountsChangeRef.current?.(res.data.counts);
    } catch {
      setError(t("loadError"));
    } finally {
      setLoading(false);
    }
  }, [festivalSlug, statusFilter, t, replyError]);

  React.useEffect(() => {
    void loadReceipts();
  }, [loadReceipts]);

  const prevRefreshKeyRef = React.useRef(refreshKey);
  React.useEffect(() => {
    if (refreshKey === undefined || refreshKey === prevRefreshKeyRef.current) {
      prevRefreshKeyRef.current = refreshKey;
      return;
    }
    prevRefreshKeyRef.current = refreshKey;
    void loadReceipts();
  }, [refreshKey, loadReceipts]);

  React.useEffect(() => {
    if (!zoomedItem) return;
    const prevFocused =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : lightboxTriggerRef.current;
    const raf = window.requestAnimationFrame(() => {
      const target = lightboxRef.current;
      if (!target) return;
      const focusables = target.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      );
      if (focusables.length > 0) focusables[0].focus();
      else target.focus();
    });
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setZoomedItem(null);
        return;
      }
      if (e.key !== "Tab") return;
      const target = lightboxRef.current;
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
  }, [zoomedItem]);

  const handleDecision = async (
    item: PaymentReceiptStaff,
    action: "approve" | "reject",
  ) => {
    if (busyId) return;
    setBusyId(item.id);
    setCardErrors((prev) => ({ ...prev, [item.id]: "" }));

    try {
      const note = (reviewNotes[item.id] ?? "").trim();
      let verifiedAmount: number | null | undefined;
      if (action === "approve") {
        const rawAmount = (
          verifiedAmounts[item.id] ?? String(item.expected_total_fee ?? 0)
        ).trim();
        if (rawAmount === "") {
          verifiedAmount = null;
        } else if (!/^\d+$/.test(rawAmount)) {
          setCardErrors((prev) => ({
            ...prev,
            [item.id]: t("invalidVerifiedAmountError"),
          }));
          setBusyId(null);
          return;
        } else {
          const parsed = Number.parseInt(rawAmount, 10);
          if (!Number.isSafeInteger(parsed) || parsed < 0) {
            setCardErrors((prev) => ({
              ...prev,
              [item.id]: t("invalidVerifiedAmountError"),
            }));
            setBusyId(null);
            return;
          }
          verifiedAmount = parsed;
        }
      }

      const res = await orOffline(
        action === "approve"
          ? approvePaymentReceipt(item.id, {
              review_note: note,
              verified_amount: verifiedAmount,
            })
          : rejectPaymentReceipt(item.id, { review_note: note }),
      );

      if (!res.ok) {
        const code = String(res.errorBody?.code ?? "");
        const message =
          code === "already_reviewed"
            ? t("alreadyReviewedError")
            : code === "invalid_verified_amount"
              ? t("invalidVerifiedAmountError")
              : replyError(res, t("actionError"));
        setCardErrors((prev) => ({ ...prev, [item.id]: message }));
        return;
      }

      await loadReceipts();
      onMutated?.();
    } catch {
      setCardErrors((prev) => ({ ...prev, [item.id]: t("actionError") }));
    } finally {
      setBusyId(null);
    }
  };

  const statusTabs: Array<{
    key: PaymentReceiptStatusEnum;
    label: string;
    count: number;
  }> = [
    { key: "PENDING", label: t("tabPending"), count: counts.pending },
    { key: "VERIFIED", label: t("tabVerified"), count: counts.verified },
    { key: "REJECTED", label: t("tabRejected"), count: counts.rejected },
    { key: "VOIDED", label: t("tabVoided"), count: counts.voided },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          role="tablist"
          aria-label={t("statusTabsLabel")}
          className="flex flex-wrap gap-2"
        >
          {statusTabs.map((tab) => (
            <button
              key={tab.key}
              type="button"
              role="tab"
              aria-selected={statusFilter === tab.key}
              onClick={() => setStatusFilter(tab.key)}
              className={cn(
                "inline-flex min-h-12 items-center gap-2 rounded-xl border px-4 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                statusFilter === tab.key
                  ? "border-primary bg-primary text-primary-foreground"
                  : "border-border bg-card text-foreground hover:bg-secondary",
              )}
            >
              <span>{tab.label}</span>
              <span
                className={cn(
                  "rounded-full px-2 py-0.5 text-base font-bold",
                  statusFilter === tab.key
                    ? "bg-primary-foreground/20 text-primary-foreground"
                    : "bg-secondary text-secondary-foreground",
                )}
              >
                {tab.count}
              </span>
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            href={`/work/events/${festivalSlug}/print-receipts`}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border bg-card px-4 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("batchPrintVerified")}</span>
          </Link>

          <Button
            type="button"
            variant="outline"
            disabled={loading}
            onClick={() => void loadReceipts()}
            className="min-h-12 text-base"
          >
            <RefreshCw
              className={cn("h-5 w-5", loading && "animate-spin")}
              aria-hidden="true"
            />
            {t("refresh")}
          </Button>
        </div>
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive"
        >
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="space-y-3">
          <div className="h-44 animate-pulse rounded-2xl border border-border bg-secondary/50" />
          <div className="h-44 animate-pulse rounded-2xl border border-border bg-secondary/50" />
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-center">
          <p className="text-base font-semibold text-foreground">
            {t("noReceiptsTitle")}
          </p>
          <p className="mt-1 text-base text-muted-foreground">
            {t("noReceiptsBody")}
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {items.map((item) => {
            const isBusy = busyId === item.id;
            const cardError = cardErrors[item.id];
            const imgSrc = mediaPath(item.image_url) || item.image_url;
            const imgFailed = Boolean(brokenImages[item.id]);
            const uploaderLabel =
              item.uploaded_by_member_name ||
              item.submitter_name ||
              t("guestSubmitterLabel");

            return (
              <article
                key={item.id}
                className="space-y-4 rounded-2xl border border-border bg-card p-5"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-base font-bold text-foreground">
                        {item.reference_code}
                      </span>
                      <Badge
                        variant={
                          item.status === "VERIFIED"
                            ? "sports"
                            : item.status === "VOIDED" || item.status === "REJECTED"
                              ? "outline"
                              : "preview"
                        }
                        className={
                          item.status === "VOIDED"
                            ? "border-destructive/50 bg-destructive/10 text-base font-bold text-destructive"
                            : "text-base"
                        }
                      >
                        {item.status === "VERIFIED"
                          ? t("tabVerified")
                          : item.status === "VOIDED"
                            ? t("tabVoided")
                            : item.status === "REJECTED"
                              ? t("tabRejected")
                              : t("tabPending")}
                      </Badge>
                    </div>
                    <p className="text-base text-muted-foreground">
                      {formatDateTime(item.created_at, locale)}
                    </p>
                  </div>

                  <div className="rounded-xl border border-border bg-secondary/40 px-3 py-2 text-base text-foreground">
                    <p>
                      <span className="font-semibold">
                        {t("uploadedByLabel")}:
                      </span>{" "}
                      {uploaderLabel}
                    </p>
                    {item.submitter_phone ? (
                      <p className="mt-0.5 flex items-center gap-1.5 text-muted-foreground">
                        <Phone className="h-4 w-4 shrink-0" aria-hidden="true" />
                        <span className="tabular-nums">
                          {item.submitter_phone}
                        </span>
                      </p>
                    ) : null}
                  </div>
                </div>

                <div className="grid gap-4 md:grid-cols-[240px_1fr]">
                  {/* Authenticated receipt thumbnail */}
                  <div className="space-y-2">
                    {imgSrc && !imgFailed ? (
                      <button
                        type="button"
                        onClick={(e) => {
                          lightboxTriggerRef.current = e.currentTarget;
                          setZoomedItem({
                            src: imgSrc,
                            refCode: item.reference_code,
                          });
                        }}
                        className="group relative block min-h-12 w-full overflow-hidden rounded-xl border border-border bg-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={imgSrc}
                          alt={t("imageAlt")}
                          onError={() =>
                            setBrokenImages((prev) => ({
                              ...prev,
                              [item.id]: true,
                            }))
                          }
                          className="h-56 w-full object-contain bg-background"
                        />
                        <span className="inline-flex min-h-12 w-full items-center justify-center gap-1.5 border-t border-border bg-secondary/70 px-3 text-base font-semibold text-foreground group-hover:bg-secondary">
                          <ZoomIn className="h-4 w-4 shrink-0" aria-hidden="true" />
                          <span>{t("zoomHint")}</span>
                        </span>
                      </button>
                    ) : (
                      <div className="flex h-48 flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-border bg-muted/40 p-4 text-center text-base text-muted-foreground">
                        <ImageOff className="h-6 w-6 shrink-0" aria-hidden="true" />
                        <span>{t("imageLoadError")}</span>
                      </div>
                    )}
                  </div>

                  {/* Receipt metadata & covered participants */}
                  <div className="min-w-0 space-y-3">
                    {(() => {
                      const expectedFee = Number(item.expected_total_fee ?? 0);
                      const unitsCount = Number(item.payable_units_count ?? 0);
                      const enteredAmount = item.amount_text
                        ? parseEnteredAmount(item.amount_text)
                        : null;
                      const showMismatch =
                        expectedFee > 0 &&
                        enteredAmount !== null &&
                        Math.abs(enteredAmount - expectedFee) > 0.001;

                      if (expectedFee <= 0 && unitsCount <= 0 && !item.amount_text) {
                        return null;
                      }

                      return (
                        <div className="space-y-2 rounded-xl border border-border bg-background p-3 text-base">
                          {expectedFee > 0 || unitsCount > 0 ? (
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="flex items-center gap-1.5 font-semibold text-muted-foreground">
                                <IndianRupee
                                  className="h-4 w-4 shrink-0"
                                  aria-hidden="true"
                                />
                                <span>{t("expectedTotalLabel")}:</span>
                              </span>
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="text-base font-bold tabular-nums text-foreground">
                                  {expectedFee > 0
                                    ? t("entryFeeAmount", { amount: expectedFee })
                                    : t("freeLabel")}
                                </span>
                                {unitsCount > 0 ? (
                                  <Badge variant="outline" className="text-base font-medium">
                                    {t("unitsCountLabel", { count: unitsCount })}
                                  </Badge>
                                ) : null}
                              </div>
                            </div>
                          ) : null}

                          {item.amount_text ? (
                            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2">
                              <span className="font-semibold text-muted-foreground">
                                {t("amountLabel")}:
                              </span>
                              <span className="font-bold text-foreground">
                                {item.amount_text}
                              </span>
                            </div>
                          ) : null}

                          {showMismatch ? (
                            <p
                              role="status"
                              className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-base font-medium text-amber-900 dark:border-amber-800 dark:bg-amber-950/50 dark:text-amber-200"
                            >
                              {t("feeMismatchHint")}
                            </p>
                          ) : null}
                        </div>
                      );
                    })()}

                    {item.transaction_note ? (
                      <div className="rounded-xl border border-border bg-background p-3 text-base">
                        <p className="font-semibold text-muted-foreground">
                          {t("transactionNoteLabel")}
                        </p>
                        <p className="mt-1 whitespace-pre-wrap break-words text-foreground">
                          {item.transaction_note}
                        </p>
                      </div>
                    ) : null}

                    <div className="space-y-2 rounded-xl border border-border bg-background p-3">
                      <p className="flex items-center gap-1.5 text-base font-semibold text-foreground">
                        <Users className="h-4 w-4 shrink-0" aria-hidden="true" />
                        <span>
                          {t("coveredParticipants")} ({item.targets.length})
                        </span>
                      </p>
                      <ul className="space-y-2">
                        {item.targets.map((target, idx) => {
                          const name = pick(locale, target.name, target.name_hi);
                          const village = pick(
                            locale,
                            target.village,
                            target.village_hi,
                          );
                          const moduleLabel = pick(
                            locale,
                            target.module_name,
                            target.module_name_hi,
                          );
                          const categoryLabel = pick(
                            locale,
                            target.category_name,
                            target.category_name_hi,
                          );
                          const hasModuleMeta = Boolean(
                            target.module_id || moduleLabel || categoryLabel,
                          );
                          const feeAmount =
                            item.status === "VERIFIED" || item.status === "VOIDED"
                              ? target.fee_amount_snapshot > 0
                                ? target.fee_amount_snapshot
                                : Number(target.entry_fee_amount ?? 0)
                              : Number(target.entry_fee_amount ?? 0);
                          const showLegacyActivities =
                            Boolean(target.activities && target.activities.length > 0) &&
                            (!hasModuleMeta || target.activities.length > 1);

                          return (
                            <li
                              key={`${item.id}-t-${target.member_id ?? target.registration_id ?? idx}`}
                              className="space-y-1.5 rounded-lg border border-border/70 bg-secondary/30 p-3 text-base"
                            >
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <p className="min-w-0 break-words font-semibold text-foreground">
                                  {name}
                                  {village ? (
                                    <span className="font-normal text-muted-foreground">
                                      {" "}
                                      · {village}
                                    </span>
                                  ) : null}
                                </p>
                                {hasModuleMeta ? (
                                  <Badge
                                    variant={feeAmount > 0 ? "secondary" : "outline"}
                                    className="shrink-0 text-base font-semibold tabular-nums"
                                  >
                                    {feeAmount > 0
                                      ? t("entryFeeAmount", { amount: feeAmount })
                                      : t("freeLabel")}
                                  </Badge>
                                ) : null}
                              </div>

                              {hasModuleMeta && (moduleLabel || categoryLabel) ? (
                                <p className="break-words text-base text-muted-foreground">
                                  {moduleLabel ? (
                                    <span>
                                      <span className="font-medium text-foreground">
                                        {t("activityLabel")}:
                                      </span>{" "}
                                      {moduleLabel}
                                    </span>
                                  ) : null}
                                  {moduleLabel && categoryLabel ? " · " : null}
                                  {categoryLabel ? (
                                    <span>
                                      <span className="font-medium text-foreground">
                                        {t("categoryLabel")}:
                                      </span>{" "}
                                      {categoryLabel}
                                    </span>
                                  ) : null}
                                </p>
                              ) : null}

                              {showLegacyActivities ? (
                                <div className="flex flex-wrap gap-1.5">
                                  {target.activities.map((act) => (
                                    <Badge
                                      key={act.registration_id}
                                      variant="outline"
                                      className="text-base font-medium"
                                    >
                                      {[
                                        pick(
                                          locale,
                                          act.activity_name,
                                          act.activity_name_hi,
                                        ),
                                        pick(
                                          locale,
                                          act.category_name,
                                          act.category_name_hi,
                                        ),
                                      ]
                                        .filter(Boolean)
                                        .join(" · ")}
                                    </Badge>
                                  ))}
                                </div>
                              ) : null}
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  </div>
                </div>

                {item.status === "PENDING" ? (
                  <div className="space-y-3 border-t border-border pt-4">
                    <label className="block space-y-1.5">
                      <span className="text-base font-semibold text-foreground">
                        {t("verifiedAmountInputLabel")}
                      </span>
                      <Input
                        type="number"
                        inputMode="numeric"
                        min={0}
                        step={1}
                        value={
                          verifiedAmounts[item.id] ??
                          String(item.expected_total_fee ?? 0)
                        }
                        onChange={(e) =>
                          setVerifiedAmounts((prev) => ({
                            ...prev,
                            [item.id]: e.target.value,
                          }))
                        }
                        placeholder={String(item.expected_total_fee ?? 0)}
                        className="min-h-12 text-base tabular-nums"
                      />
                      <span className="block text-base text-muted-foreground">
                        {t("verifiedAmountInputHint", {
                          amount: Number(item.expected_total_fee ?? 0),
                        })}
                      </span>
                    </label>

                    <label className="block space-y-1.5">
                      <span className="text-base font-semibold text-foreground">
                        {t("reviewNoteLabel")}
                      </span>
                      <Input
                        value={reviewNotes[item.id] ?? ""}
                        onChange={(e) =>
                          setReviewNotes((prev) => ({
                            ...prev,
                            [item.id]: e.target.value,
                          }))
                        }
                        maxLength={300}
                        placeholder={t("reviewNotePlaceholder")}
                        className="min-h-12 text-base"
                      />
                    </label>

                    {cardError ? (
                      <div
                        role="alert"
                        className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive"
                      >
                        {cardError}
                      </div>
                    ) : null}

                    <div className="flex flex-col gap-3 sm:flex-row">
                      <Button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleDecision(item, "approve")}
                        className="min-h-12 flex-1 text-base"
                      >
                        <Check className="h-5 w-5" aria-hidden="true" />
                        {isBusy ? t("approving") : t("approveButton")}
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        disabled={isBusy}
                        onClick={() => void handleDecision(item, "reject")}
                        className="min-h-12 flex-1 text-base"
                      >
                        <X className="h-5 w-5" aria-hidden="true" />
                        {isBusy ? t("rejecting") : t("rejectButton")}
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-3 rounded-xl border border-border bg-secondary/30 p-3 text-base text-muted-foreground">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0 space-y-1">
                        {item.verified_amount !== null &&
                        item.verified_amount !== undefined &&
                        (item.status === "VERIFIED" ||
                          item.status === "VOIDED") ? (
                          <p className="font-semibold tabular-nums text-foreground">
                            {t("verifiedAmountSaved", {
                              amount: item.verified_amount,
                            })}
                          </p>
                        ) : null}
                        <p>
                          {t("reviewedBy", {
                            reviewer: item.reviewed_by_name || t("staffLabel"),
                            time: formatDateTime(item.reviewed_at, locale),
                          })}
                        </p>
                        {item.review_note ? (
                          <p className="whitespace-pre-wrap break-words text-foreground">
                            {item.review_note}
                          </p>
                        ) : null}
                      </div>

                      {item.status === "VERIFIED" || item.status === "VOIDED" ? (
                        <div className="flex flex-wrap gap-2">
                          <Link
                            href={`/events/${festivalSlug}/receipts/${item.id}/print`}
                            className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-border bg-background px-4 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            <Printer
                              className="h-5 w-5 shrink-0"
                              aria-hidden="true"
                            />
                            <span>{t("printReceipt")}</span>
                          </Link>
                          {canManageFestival && item.status === "VERIFIED" ? (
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
                              <span>{t("revokeVerification")}</span>
                            </Button>
                          ) : null}
                        </div>
                      ) : null}
                    </div>

                    {item.status === "VOIDED" ? (
                      <div
                        role="status"
                        className="space-y-1 rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive"
                      >
                        <p className="flex items-center gap-2 font-bold">
                          <Ban className="h-5 w-5 shrink-0" aria-hidden="true" />
                          <span>{t("voidedBannerLabel")}</span>
                        </p>
                        {item.void_reason ? (
                          <p className="break-words text-foreground">
                            <span className="font-semibold">
                              {t("voidReasonLabel")}:{" "}
                            </span>
                            <span>{item.void_reason}</span>
                          </p>
                        ) : null}
                        {item.voided_by_name || item.voided_at ? (
                          <p className="text-foreground">
                            {t("voidedBy", {
                              reviewer: item.voided_by_name || t("staffLabel"),
                              time: formatDateTime(item.voided_at, locale),
                            })}
                          </p>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}

      {/* Full-screen lightbox modal */}
      {zoomedItem ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={zoomedItem.refCode}
          onClick={() => setZoomedItem(null)}
          className="fixed inset-0 z-50 flex flex-col items-center justify-center gap-4 bg-black/85 p-4"
        >
          <div
            ref={lightboxRef}
            tabIndex={-1}
            onClick={(e) => e.stopPropagation()}
            className="flex max-h-[92vh] w-full max-w-4xl flex-col gap-3 rounded-2xl bg-card p-3 shadow-2xl focus:outline-none"
          >
            <div className="flex items-center justify-between gap-3">
              <span className="font-mono text-base font-bold text-foreground">
                {zoomedItem.refCode}
              </span>
              <Button
                type="button"
                variant="outline"
                onClick={() => setZoomedItem(null)}
                className="min-h-12 text-base"
              >
                <X className="h-5 w-5" aria-hidden="true" />
                {t("closeZoom")}
              </Button>
            </div>
            <div className="overflow-auto rounded-xl bg-black/5">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={zoomedItem.src}
                alt={t("imageAlt")}
                className="mx-auto max-h-[75vh] w-auto object-contain"
              />
            </div>
          </div>
        </div>
      ) : null}
      <RevokeReceiptModal
        receipt={revokeTarget}
        onClose={() => setRevokeTarget(null)}
        onRevoked={async () => {
          await loadReceipts();
          onMutated?.();
        }}
      />
    </div>
  );
}
