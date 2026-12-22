"use client";

import {
  ChevronDown,
  ChevronUp,
  Lock,
  Printer,
  ReceiptText,
  UserCheck,
} from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { MyInvoiceButton } from "@/components/domain/events/my-invoice-button";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { answerValue } from "@/lib/events/intake";
import {
  type EntryPaymentDisplayStatusEnum,
  type MySheetStatusResponse,
} from "@/lib/events/sheet-api";
import { pick } from "@/lib/pick";

function paymentBadgeVariant(status: EntryPaymentDisplayStatusEnum) {
  switch (status) {
    case "VERIFIED":
      return "sports" as const;
    case "PENDING":
      return "preview" as const;
    case "REJECTED":
      return "outline" as const;
    case "FREE":
      return "secondary" as const;
    default:
      return "secondary" as const;
  }
}

export function MySheetStatusStrip({
  status,
  festivalSlug,
  feeInstructions = "",
  feeInstructionsHi = "",
  asksForPhotos = false,
  onUploadReceipt,
}: {
  status: MySheetStatusResponse | null;
  festivalSlug?: string;
  feeInstructions?: string;
  feeInstructionsHi?: string;
  /** False when the fee is paid in cash at the venue: then people get their invoice instead. */
  asksForPhotos?: boolean;
  onUploadReceipt: () => void;
}) {
  const t = useTranslations("mySheetStatus");
  const tQueue = useTranslations("callingQueue");
  const locale = useLocale();
  const routeParams = useParams<{ slug?: string }>();
  const resolvedSlug = festivalSlug || String(routeParams?.slug ?? "");
  const [expanded, setExpanded] = React.useState(true);

  if (!status) return null;

  const feeSummary = status.fee_summary;
  const hasFeeTracking =
    (feeSummary?.total_payable ?? 0) > 0 ||
    (feeSummary?.verified_amount ?? 0) > 0 ||
    (feeSummary?.pending_amount ?? 0) > 0;
  const allEntriesFree =
    status.my_entries.length > 0 &&
    status.my_entries.every((entry) => entry.payment_status === "FREE");

  const hasContent =
    status.my_entries.length > 0 ||
    status.my_claims.length > 0 ||
    status.my_edit_suggestions.length > 0 ||
    status.my_payment_receipts.length > 0 ||
    status.my_payment_status !== "UNVERIFIED" ||
    hasFeeTracking;

  if (!hasContent) return null;

  const formatPaymentLabel = (val: EntryPaymentDisplayStatusEnum): string => {
    switch (val) {
      case "FREE":
        return t("paymentFree");
      case "VERIFIED":
        return t("paymentVerified");
      case "PENDING":
        return t("paymentPending");
      case "REJECTED":
        return t("paymentRejected");
      default:
        return t("paymentUnverified");
    }
  };

  const overallPaymentStatus: EntryPaymentDisplayStatusEnum = allEntriesFree
    ? "FREE"
    : hasFeeTracking
      ? feeSummary.balance_due === 0 && feeSummary.total_payable > 0
        ? "VERIFIED"
        : status.my_entries.some((e) => e.payment_status === "REJECTED") &&
            feeSummary.pending_amount === 0
          ? "REJECTED"
          : feeSummary.pending_amount > 0 && feeSummary.balance_due > 0
            ? "PENDING"
            : status.my_payment_status
      : status.my_payment_status;

  const paymentLabel = formatPaymentLabel(overallPaymentStatus);
  const feeInstructionsText = pick(locale, feeInstructions, feeInstructionsHi);

  const rejectedReceipt = status.my_payment_receipts.find(
    (r) => r.status === "REJECTED" && r.review_note,
  );
  const officialReceipts = status.my_payment_receipts.filter(
    (r) => r.has_official_receipt,
  );
  const rejectionNote =
    overallPaymentStatus === "REJECTED"
      ? status.my_payment_note ||
        status.my_entries.find(
          (e) => e.payment_status === "REJECTED" && e.payment_note,
        )?.payment_note ||
        rejectedReceipt?.review_note ||
        ""
      : "";

  return (
    <section
      aria-label={t("title")}
      className="overflow-hidden rounded-2xl border border-primary/30 bg-primary/5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <UserCheck className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
          <h2 className="break-words text-base font-bold text-foreground">
            {t("title")}
          </h2>
          <Badge
            variant={paymentBadgeVariant(overallPaymentStatus)}
            className="text-base"
          >
            {paymentLabel}
          </Badge>
        </div>

        <Button
          type="button"
          variant="ghost"
          onClick={() => setExpanded((prev) => !prev)}
          aria-expanded={expanded}
          className="min-h-12 text-base"
        >
          {expanded ? (
            <>
              <ChevronUp className="h-5 w-5" aria-hidden="true" />
              {t("collapse")}
            </>
          ) : (
            <>
              <ChevronDown className="h-5 w-5" aria-hidden="true" />
              {t("expand")}
            </>
          )}
        </Button>
      </div>

      {expanded ? (
        <div className="space-y-4 border-t border-primary/20 bg-card/80 p-4">
          {feeInstructionsText ? (
            <div className="space-y-1 rounded-xl border border-border bg-secondary/40 p-3 text-base text-foreground">
              <p className="font-bold">{t("feeInstructionsHeading")}</p>
              <p className="whitespace-pre-wrap break-words leading-relaxed text-muted-foreground">
                {feeInstructionsText}
              </p>
            </div>
          ) : null}

          {rejectionNote ? (
            <div className="rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-base text-destructive">
              <span className="font-semibold">{t("rejectionReason")}: </span>
              <span className="break-words">{rejectionNote}</span>
            </div>
          ) : null}

          <div className="grid gap-4 md:grid-cols-2">
            {/* My Entries */}
            <div className="space-y-2">
              <p className="text-base font-bold text-foreground">
                {t("myEntries")} ({status.my_entries.length})
              </p>
              {status.my_entries.length === 0 ? (
                <p className="text-base text-muted-foreground">{t("emptyHint")}</p>
              ) : (
                <ul className="space-y-2">
                  {status.my_entries.map((entry) => {
                    const act = pick(locale, entry.activity_name, entry.activity_name_hi);
                    const cat = pick(locale, entry.category_name, entry.category_name_hi);
                    const partner = pick(locale, entry.partner_team, entry.partner_team_hi);
                    const isFree = (entry.entry_fee_amount ?? 0) <= 0;
                    const entryPaymentStatus: EntryPaymentDisplayStatusEnum =
                      entry.payment_status ?? (isFree ? "FREE" : "UNVERIFIED");
                    return (
                      <li
                        key={entry.registration_id}
                        className="rounded-xl border border-border bg-card p-3 text-base"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="break-words font-semibold text-foreground">
                            {act} · {cat}
                          </span>
                          <div className="flex flex-wrap items-center gap-1.5">
                            {hasFeeTracking || !isFree ? (
                              <Badge variant="outline" className="text-base">
                                {isFree
                                  ? t("entryFeeFree")
                                  : `₹${entry.entry_fee_amount}`}
                              </Badge>
                            ) : null}
                            <Badge
                              variant={paymentBadgeVariant(entryPaymentStatus)}
                              className="text-base"
                            >
                              {formatPaymentLabel(entryPaymentStatus)}
                            </Badge>
                            {entry.is_locked_for_draw ? (
                              <Badge variant="secondary" className="text-base">
                                <Lock className="h-4 w-4" aria-hidden="true" />
                                {t("locked")}
                              </Badge>
                            ) : entry.needs_partner ? (
                              <Badge variant="preview" className="text-base">
                                {t("lookingForPartner")}
                              </Badge>
                            ) : null}
                          </div>
                        </div>
                        {!entry.needs_partner && partner ? (
                          <p className="mt-1 break-words text-base text-muted-foreground">
                            {partner}
                          </p>
                        ) : null}
                        {(entry.custom_intake_responses ?? []).length > 0 ||
                        entry.rules_declaration_accepted_at ? (
                          <div className="mt-2 space-y-1 rounded-lg border border-border bg-secondary/40 px-3 py-2 text-base">
                            <p className="font-semibold text-foreground">{t("entryAnswers")}</p>
                            <dl className="space-y-1">
                              {(entry.custom_intake_responses ?? []).map((answer) => (
                                <div key={answer.key}>
                                  <dt className="text-base text-muted-foreground">
                                    {pick(locale, answer.label, answer.label_hi) || answer.key}
                                  </dt>
                                  <dd className="break-words text-foreground">
                                    {answerValue(locale, answer)}
                                  </dd>
                                </div>
                              ))}
                            </dl>
                            {entry.rules_declaration_accepted_at ? (
                              <p className="text-foreground">{t("rulesAccepted")}</p>
                            ) : null}
                          </div>
                        ) : null}
                        {entry.calling_slot_number != null ? (
                          <div className="mt-2 space-y-1 rounded-lg border border-indigo-200 bg-indigo-50/70 px-3 py-2 text-base dark:border-indigo-900 dark:bg-indigo-950/40">
                            <p className="font-bold text-indigo-900 tabular-nums dark:text-indigo-200">
                              {entry.calling_now_on_stage_slot != null
                                ? tQueue("confirmedSlotProgress", {
                                    current: entry.calling_now_on_stage_slot,
                                    yours: entry.calling_slot_number,
                                  })
                                : tQueue("confirmedSlotOnly", {
                                    yours: entry.calling_slot_number,
                                  })}
                            </p>
                            {(entry.calling_session_starts_at ||
                              pick(
                                locale,
                                entry.calling_stage_label,
                                entry.calling_stage_label_hi,
                              )) ? (
                              <p className="text-base text-muted-foreground">
                                {entry.calling_session_starts_at
                                  ? tQueue("sessionStartsDisplay", {
                                      time: new Intl.DateTimeFormat(
                                        locale === "hi" ? "hi-IN" : "en-IN",
                                        {
                                          day: "numeric",
                                          month: "short",
                                          hour: "numeric",
                                          minute: "2-digit",
                                          timeZone: "Asia/Kolkata",
                                        },
                                      ).format(new Date(entry.calling_session_starts_at)),
                                    })
                                  : null}
                                {entry.calling_session_starts_at &&
                                pick(
                                  locale,
                                  entry.calling_stage_label,
                                  entry.calling_stage_label_hi,
                                )
                                  ? " · "
                                  : null}
                                {pick(
                                  locale,
                                  entry.calling_stage_label,
                                  entry.calling_stage_label_hi,
                                )
                                  ? tQueue("stageDisplay", {
                                      stage: pick(
                                        locale,
                                        entry.calling_stage_label,
                                        entry.calling_stage_label_hi,
                                      ),
                                    })
                                  : null}
                              </p>
                            ) : null}
                          </div>
                        ) : null}
                        {entryPaymentStatus === "REJECTED" && entry.payment_note ? (
                          <p className="mt-1 break-words text-base text-destructive">
                            {t("rejectionReason")}: {entry.payment_note}
                          </p>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            {/* Payments, Fee Summary, Claims & Edits */}
            <div className="space-y-3">
              {hasFeeTracking && feeSummary ? (
                <div className="space-y-3 rounded-xl border border-primary/25 bg-primary/5 p-3.5 text-base">
                  <p className="font-bold text-foreground">
                    {t("feeSummaryHeading")}
                  </p>
                  <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
                    <div>
                      <dt className="text-base text-muted-foreground">
                        {t("totalPayableLabel")}
                      </dt>
                      <dd className="font-mono text-lg font-bold text-foreground">
                        ₹{feeSummary.total_payable}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-base text-muted-foreground">
                        {t("verifiedAmountLabel")}
                      </dt>
                      <dd className="font-mono text-lg font-bold text-foreground">
                        ₹{feeSummary.verified_amount}
                      </dd>
                    </div>
                    {feeSummary.pending_amount > 0 ? (
                      <div>
                        <dt className="text-base text-muted-foreground">
                          {t("pendingAmountLabel")}
                        </dt>
                        <dd className="font-mono text-lg font-bold text-foreground">
                          ₹{feeSummary.pending_amount}
                        </dd>
                      </div>
                    ) : null}
                    <div>
                      <dt className="text-base text-muted-foreground">
                        {t("balanceDueLabel")}
                      </dt>
                      <dd className="font-mono text-lg font-bold text-foreground">
                        ₹{feeSummary.balance_due}
                      </dd>
                    </div>
                  </dl>
                  <div className="flex flex-wrap gap-2 text-base text-muted-foreground">
                    <span>
                      {t("paidUnitsLabel", {
                        count: feeSummary.paid_units_count,
                      })}
                    </span>
                    <span>·</span>
                    <span>
                      {t("unpaidUnitsLabel", {
                        count: feeSummary.unpaid_units_count,
                      })}
                    </span>
                  </div>
                </div>
              ) : null}

              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-card p-3">
                <div className="min-w-0 space-y-1">
                  <p className="text-base font-bold text-foreground">
                    {t("myPayments")}
                  </p>
                  <Badge
                    variant={paymentBadgeVariant(overallPaymentStatus)}
                    className="text-base"
                  >
                    {paymentLabel}
                  </Badge>
                </div>
                {!asksForPhotos ? (
                  status.my_entries.length > 0 && resolvedSlug ? (
                    <MyInvoiceButton slug={resolvedSlug} />
                  ) : null
                ) : status.my_entries.length > 0 ||
                  status.my_payment_receipts.length > 0 ? (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={onUploadReceipt}
                    className="min-h-12 text-base"
                  >
                    <ReceiptText className="h-5 w-5" aria-hidden="true" />
                    {overallPaymentStatus === "REJECTED" ||
                    status.my_payment_receipts.length > 0
                      ? t("uploadNewReceipt")
                      : t("uploadReceipt")}
                  </Button>
                ) : null}
              </div>

              {officialReceipts.length > 0 ? (
                <div className="space-y-2">
                  <p className="text-base font-bold text-foreground">
                    {t("officialReceiptsHeading")}
                  </p>
                  <ul className="space-y-2">
                    {officialReceipts.map((receipt) => {
                      const isVoided = receipt.status === "VOIDED";
                      return (
                        <li
                          key={receipt.id}
                          className="space-y-2 rounded-xl border border-border bg-card p-3 text-base"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="min-w-0 space-y-0.5">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-mono text-base font-bold text-foreground">
                                  {receipt.reference_code}
                                </span>
                                <Badge
                                  variant={isVoided ? "outline" : "sports"}
                                  className={
                                    isVoided
                                      ? "border-destructive/50 bg-destructive/10 text-base font-bold text-destructive"
                                      : "text-base"
                                  }
                                >
                                  {isVoided
                                    ? t("paymentVoided")
                                    : t("paymentVerified")}
                                </Badge>
                              </div>
                              {receipt.verified_amount !== null &&
                              receipt.verified_amount !== undefined ? (
                                <p className="text-base font-semibold tabular-nums text-foreground">
                                  {t("receiptVerifiedAmount", {
                                    amount: receipt.verified_amount,
                                  })}
                                </p>
                              ) : null}
                            </div>

                            {resolvedSlug ? (
                              <Link
                                href={`/events/${resolvedSlug}/receipts/${receipt.id}/print`}
                                className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-border bg-background px-4 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                              >
                                <Printer
                                  className="h-5 w-5 shrink-0"
                                  aria-hidden="true"
                                />
                                <span>{t("viewPrintReceipt")}</span>
                              </Link>
                            ) : null}
                          </div>

                          {isVoided && receipt.void_reason ? (
                            <p className="break-words rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-base text-destructive">
                              <span className="font-semibold">
                                {t("voidReasonLabel")}:{" "}
                              </span>
                              <span>{receipt.void_reason}</span>
                            </p>
                          ) : null}
                        </li>
                      );
                    })}
                  </ul>
                </div>
              ) : null}

              {status.my_claims.length > 0 ? (
                <div className="space-y-2">
                  <p className="text-base font-bold text-foreground">
                    {t("myClaims")}
                  </p>
                  {status.my_claims.map((claim) => {
                    const guestName = pick(
                      locale,
                      claim.target_guest_name,
                      claim.target_guest_name_hi,
                    );
                    const badgeText =
                      claim.status === "APPROVED"
                        ? t("claimApproved")
                        : claim.status === "REJECTED"
                          ? t("claimRejected")
                          : t("claimPending");
                    return (
                      <div
                        key={claim.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-card p-3 text-base"
                      >
                        <div className="min-w-0">
                          <p className="break-words font-semibold text-foreground">
                            {guestName}
                          </p>
                          <p className="font-mono text-base text-muted-foreground">
                            {t("referenceCode", { code: claim.reference_code })}
                          </p>
                        </div>
                        <Badge
                          variant={
                            claim.status === "APPROVED"
                              ? "sports"
                              : claim.status === "REJECTED"
                                ? "outline"
                                : "preview"
                          }
                          className="text-base"
                        >
                          {badgeText}
                        </Badge>
                      </div>
                    );
                  })}
                </div>
              ) : null}

              {status.my_edit_suggestions.length > 0 ? (
                <div className="space-y-2">
                  <p className="text-base font-bold text-foreground">
                    {t("myEdits")}
                  </p>
                  {status.my_edit_suggestions.map((edit) => {
                    const badgeText =
                      edit.status === "APPROVED"
                        ? t("editApproved")
                        : edit.status === "REJECTED"
                          ? t("editRejected")
                          : t("editPending");
                    return (
                      <div
                        key={edit.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-card p-3 text-base"
                      >
                        <div className="min-w-0">
                          <p className="break-words font-semibold text-foreground">
                            {edit.player_name}
                          </p>
                          <p className="font-mono text-base text-muted-foreground">
                            {t("referenceCode", { code: edit.reference_code })}
                          </p>
                        </div>
                        <Badge
                          variant={
                            edit.status === "APPROVED"
                              ? "sports"
                              : edit.status === "REJECTED"
                                ? "outline"
                                : "preview"
                          }
                          className="text-base"
                        >
                          {badgeText}
                        </Badge>
                      </div>
                    );
                  })}
                </div>
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
