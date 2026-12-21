"use client";

import {
  ChevronDown,
  ChevronUp,
  Lock,
  ReceiptText,
  UserCheck,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  type MySheetStatusResponse,
  type ParticipantPaymentStatusEnum,
} from "@/lib/events/sheet-api";
import { pick } from "@/lib/pick";

function paymentBadgeVariant(status: ParticipantPaymentStatusEnum) {
  switch (status) {
    case "VERIFIED":
      return "sports" as const;
    case "PENDING":
      return "preview" as const;
    case "REJECTED":
      return "outline" as const;
    default:
      return "secondary" as const;
  }
}

export function MySheetStatusStrip({
  status,
  onUploadReceipt,
}: {
  status: MySheetStatusResponse | null;
  onUploadReceipt: () => void;
}) {
  const t = useTranslations("mySheetStatus");
  const locale = useLocale();
  const [expanded, setExpanded] = React.useState(true);

  if (!status) return null;

  const hasContent =
    status.my_entries.length > 0 ||
    status.my_claims.length > 0 ||
    status.my_edit_suggestions.length > 0 ||
    status.my_payment_receipts.length > 0 ||
    status.my_payment_status !== "UNVERIFIED";

  if (!hasContent) return null;

  const paymentLabel = (() => {
    switch (status.my_payment_status) {
      case "VERIFIED":
        return t("paymentVerified");
      case "PENDING":
        return t("paymentPending");
      case "REJECTED":
        return t("paymentRejected");
      default:
        return t("paymentUnverified");
    }
  })();

  const rejectedReceipt = status.my_payment_receipts.find(
    (r) => r.status === "REJECTED" && r.review_note,
  );
  const rejectionNote =
    status.my_payment_status === "REJECTED"
      ? status.my_payment_note || rejectedReceipt?.review_note || ""
      : "";

  return (
    <section
      aria-label={t("title")}
      className="overflow-hidden rounded-2xl border border-primary/30 bg-primary/5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
        <div className="flex min-w-0 items-center gap-2">
          <UserCheck className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
          <h2 className="break-words text-base font-bold text-foreground">
            {t("title")}
          </h2>
          <Badge
            variant={paymentBadgeVariant(status.my_payment_status)}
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
                    return (
                      <li
                        key={entry.registration_id}
                        className="rounded-xl border border-border bg-card p-3 text-base"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">
                            {act} · {cat}
                          </span>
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
                        {!entry.needs_partner && partner ? (
                          <p className="mt-1 break-words text-base text-muted-foreground">
                            {partner}
                          </p>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>

            {/* Payments, Claims & Edits */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-card p-3">
                <div className="min-w-0 space-y-1">
                  <p className="text-base font-bold text-foreground">
                    {t("myPayments")}
                  </p>
                  <Badge
                    variant={paymentBadgeVariant(status.my_payment_status)}
                    className="text-base"
                  >
                    {paymentLabel}
                  </Badge>
                </div>
                {status.my_entries.length > 0 ||
                status.my_payment_receipts.length > 0 ? (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={onUploadReceipt}
                    className="min-h-12 text-base"
                  >
                    <ReceiptText className="h-5 w-5" aria-hidden="true" />
                    {status.my_payment_status === "REJECTED" ||
                    status.my_payment_receipts.length > 0
                      ? t("uploadNewReceipt")
                      : t("uploadReceipt")}
                  </Button>
                ) : null}
              </div>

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
