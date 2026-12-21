"use client";

import { ArrowLeft, Lock, Printer, RefreshCw } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import {
  OfficialPaymentReceiptCard,
  type OfficialReceiptCardData,
  type OfficialReceiptCardLabels,
  type OfficialReceiptLangMode,
} from "@/components/domain/events/official-receipt-card";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import {
  fetchOfficialPaymentReceipt,
  type OfficialPaymentReceipt,
} from "@/lib/events/sheet-api";
import { cn } from "@/lib/utils";

type ErrorKind = "denied" | "not_verified" | "not_found" | "generic";

function toCardData(receipt: OfficialPaymentReceipt): OfficialReceiptCardData {
  return {
    id: receipt.id,
    reference_code: receipt.reference_code,
    status: receipt.status === "VOIDED" ? "VOIDED" : "VERIFIED",
    festival: {
      slug: receipt.festival.slug,
      title: receipt.festival.title,
      title_hi: receipt.festival.title_hi,
      start_date: receipt.festival.start_date,
      end_date: receipt.festival.end_date,
      venue: receipt.festival.venue,
      venue_hi: receipt.festival.venue_hi,
    },
    verified_amount: receipt.verified_amount,
    expected_total_fee: receipt.expected_total_fee,
    transaction_note: receipt.transaction_note,
    verified_by_name: receipt.verified_by_name,
    verified_at: receipt.verified_at,
    voided_by_name: receipt.voided_by_name,
    voided_at: receipt.voided_at,
    void_reason: receipt.void_reason,
    items: receipt.items.map((item) => ({
      participant_name: item.participant_name,
      participant_name_hi: item.participant_name_hi,
      village_unit: item.village_unit,
      village_unit_hi: item.village_unit_hi,
      module_name: item.module_name,
      module_name_hi: item.module_name_hi,
      category_name: item.category_name,
      fee_amount: item.fee_amount,
    })),
  };
}

export default function OfficialPaymentReceiptPrintPage() {
  const params = useParams<{ slug: string; receiptId: string }>();
  const slug = String(params?.slug ?? "");
  const receiptId = String(params?.receiptId ?? "");
  const t = useTranslations("officialReceipt");
  const locale = useLocale();

  const [langMode, setLangMode] = React.useState<OfficialReceiptLangMode>(
    locale === "hi" ? "hi" : "both",
  );
  const [receipt, setReceipt] = React.useState<OfficialReceiptCardData | null>(
    null,
  );
  const [loading, setLoading] = React.useState(true);
  const [errorKind, setErrorKind] = React.useState<ErrorKind | null>(null);

  const loadReceipt = React.useCallback(async () => {
    if (!receiptId) {
      setReceipt(null);
      setErrorKind("not_found");
      setLoading(false);
      return;
    }

    setLoading(true);
    setErrorKind(null);
    setReceipt(null);

    try {
      const res = await fetchOfficialPaymentReceipt(receiptId);
      if (res.status === 401 || res.status === 403) {
        setErrorKind("denied");
        return;
      }
      if (res.status === 409) {
        setErrorKind("not_verified");
        return;
      }
      if (res.status === 404) {
        setErrorKind("not_found");
        return;
      }
      if (!res.ok || !res.data) {
        setErrorKind("generic");
        return;
      }
      setReceipt(toCardData(res.data));
    } catch {
      setErrorKind("generic");
    } finally {
      setLoading(false);
    }
  }, [receiptId]);

  React.useEffect(() => {
    void loadReceipt();
  }, [loadReceipt]);

  const cardLabels: OfficialReceiptCardLabels = React.useMemo(
    () => ({
      title: t("cardTitle"),
      receiptCode: t("receiptCodeLabel"),
      statusVerified: t("statusVerified"),
      statusVoided: t("statusVoided"),
      voidedBannerTitle: t("voidedBannerTitle"),
      voidReason: t("voidReasonLabel"),
      voidedBy: t("voidedByLabel"),
      voidedAt: t("voidedAtLabel"),
      itemsHeading: t("itemsHeading"),
      colParticipant: t("colParticipant"),
      colVillage: t("colVillage"),
      colActivity: t("colActivity"),
      colCategory: t("colCategory"),
      colFee: t("colFee"),
      freeLabel: t("freeLabel"),
      noItems: t("noItems"),
      expectedTotal: t("expectedTotalLabel"),
      verifiedTotal: t("verifiedTotalLabel"),
      adjustedAmountNote: t("adjustedAmountNote"),
      transactionNote: t("transactionNoteLabel"),
      verifiedBy: t("verifiedByLabel"),
      verifiedAt: t("verifiedAtLabel"),
      staffFallback: t("staffFallback"),
      footerNote: t("footerNote"),
    }),
    [t],
  );

  const langOptions: Array<{ key: OfficialReceiptLangMode; label: string }> = [
    { key: "en", label: t("langEn") },
    { key: "hi", label: t("langHi") },
    { key: "both", label: t("langBoth") },
  ];

  const backHref = slug ? `/events/${slug}/participants` : "/";

  return (
    <div className="mx-auto w-full max-w-3xl space-y-5 px-4 py-6 print:max-w-none print:space-y-0 print:px-0 print:py-0">
      <div className="flex flex-col gap-3 print:hidden sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
        <Link
          href={backHref}
          className="inline-flex min-h-12 items-center gap-2 rounded-xl px-2 text-base font-semibold text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
          <span>{t("backToSheet")}</span>
        </Link>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label={t("languageLabel")}
            className="inline-flex rounded-xl border border-border bg-card p-1"
          >
            {langOptions.map((opt) => (
              <button
                key={opt.key}
                type="button"
                aria-pressed={langMode === opt.key}
                onClick={() => setLangMode(opt.key)}
                className={cn(
                  "min-h-12 rounded-lg px-3 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  langMode === opt.key
                    ? "bg-primary text-primary-foreground"
                    : "text-foreground hover:bg-secondary",
                )}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <Button
            type="button"
            disabled={!receipt || loading}
            onClick={() => window.print()}
            className="min-h-12 px-5 text-base font-bold"
          >
            <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("printButton")}</span>
          </Button>
        </div>
      </div>

      {loading ? (
        <div
          role="status"
          aria-live="polite"
          className="space-y-4 rounded-2xl border border-border bg-card p-6 text-center text-base text-muted-foreground"
        >
          <div className="mx-auto h-8 w-8 animate-spin rounded-full border-4 border-primary/30 border-t-primary" />
          <p>{t("loading")}</p>
        </div>
      ) : errorKind ? (
        <section
          role="alert"
          className="mx-auto max-w-xl space-y-4 rounded-2xl border border-destructive/40 bg-card p-6 text-center"
        >
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
            <Lock className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="font-heading text-xl font-bold text-foreground">
            {errorKind === "denied"
              ? t("accessDeniedTitle")
              : errorKind === "not_verified"
                ? t("notVerifiedTitle")
                : errorKind === "not_found"
                  ? t("notFoundTitle")
                  : t("loadErrorTitle")}
          </h1>
          <p className="text-base leading-relaxed text-muted-foreground">
            {errorKind === "denied"
              ? t("accessDeniedBody")
              : errorKind === "not_verified"
                ? t("notVerifiedBody")
                : errorKind === "not_found"
                  ? t("notFoundBody")
                  : t("loadErrorBody")}
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            {errorKind === "generic" ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => void loadReceipt()}
                className="min-h-12 text-base"
              >
                <RefreshCw className="h-5 w-5" aria-hidden="true" />
                {t("retryButton")}
              </Button>
            ) : null}
            <Link
              href={backHref}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-xl border border-border bg-background px-5 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{t("backToSheet")}</span>
            </Link>
          </div>
        </section>
      ) : receipt ? (
        <OfficialPaymentReceiptCard
          receipt={receipt}
          langMode={langMode}
          labels={cardLabels}
        />
      ) : null}
    </div>
  );
}
