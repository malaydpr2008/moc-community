"use client";

import { ArrowLeft, Lock, Printer, RefreshCw } from "lucide-react";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import * as React from "react";

import {
  OfficialPaymentReceiptCard,
  type OfficialReceiptCardData,
  type OfficialReceiptCardLabels,
  type OfficialReceiptFestivalData,
  type OfficialReceiptLangMode,
} from "@/components/domain/events/official-receipt-card";
import { useReplyError } from "@/components/domain/events/use-reply-error";
import { Button } from "@/components/ui/button";
import { Link } from "@/i18n/routing";
import { orOffline } from "@/lib/connection";
import { fetchFestivalDetail } from "@/lib/events/api";
import {
  fetchFestivalPaymentReceipts,
  type PaymentReceiptStaff,
} from "@/lib/events/sheet-api";
import { pick } from "@/lib/pick";
import { cn } from "@/lib/utils";

interface VillageOption {
  value: string;
  label: string;
  labelHi: string;
}

function collectVillages(receipts: PaymentReceiptStaff[]): VillageOption[] {
  const seen = new Map<string, VillageOption>();
  for (const r of receipts) {
    for (const target of r.targets) {
      const en = (target.village ?? "").trim();
      const hi = (target.village_hi ?? "").trim();
      const primary = en || hi;
      if (!primary) continue;
      const key = primary.toLowerCase();
      if (!seen.has(key)) {
        seen.set(key, { value: primary, label: en || hi, labelHi: hi || en });
      }
    }
  }
  return Array.from(seen.values()).sort((a, b) =>
    a.label.localeCompare(b.label, "en", { sensitivity: "base" }),
  );
}

/**
 * Maps a staff receipt + festival metadata to the privacy-safe official receipt
 * card shape. Intentionally omits `submitter_phone` and raw `image_url`.
 */
function staffReceiptToCardData(
  receipt: PaymentReceiptStaff,
  festival: OfficialReceiptFestivalData,
): OfficialReceiptCardData {
  return {
    id: receipt.id,
    reference_code: receipt.reference_code,
    status: receipt.status === "VOIDED" ? "VOIDED" : "VERIFIED",
    festival,
    verified_amount: receipt.verified_amount,
    expected_total_fee: receipt.expected_total_fee,
    transaction_note: receipt.transaction_note,
    verified_by_name: receipt.reviewed_by_name,
    verified_at: receipt.reviewed_at,
    voided_by_name: receipt.voided_by_name,
    voided_at: receipt.voided_at,
    void_reason: receipt.void_reason,
    items: receipt.targets.map((target) => ({
      participant_name: target.name,
      participant_name_hi: target.name_hi,
      village_unit: target.village,
      village_unit_hi: target.village_hi,
      module_name: target.module_name,
      module_name_hi: target.module_name_hi,
      category_name: target.category_name,
      category_name_hi: target.category_name_hi,
      fee_amount:
        target.fee_amount_snapshot > 0
          ? target.fee_amount_snapshot
          : target.entry_fee_amount,
    })),
  };
}

export default function BatchPrintVerifiedReceiptsPage() {
  const params = useParams<{ slug: string }>();
  const slug = String(params?.slug ?? "");
  const t = useTranslations("officialReceipt");
  const replyError = useReplyError();
  const locale = useLocale();

  const [langMode, setLangMode] = React.useState<OfficialReceiptLangMode>(
    locale === "hi" ? "hi" : "both",
  );
  const [villageFilter, setVillageFilter] = React.useState("");
  const [villageOptions, setVillageOptions] = React.useState<VillageOption[]>(
    [],
  );
  const [festival, setFestival] = React.useState<OfficialReceiptFestivalData>({
    slug,
    title: slug,
  });
  const [receipts, setReceipts] = React.useState<PaymentReceiptStaff[]>([]);
  const [loading, setLoading] = React.useState(true);
  const [denied, setDenied] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (!slug) return;
    let active = true;
    fetchFestivalDetail(slug)
      .then((res) => {
        if (!active || !res.ok || !res.data) return;
        setFestival({
          slug: res.data.slug || slug,
          title: res.data.title || slug,
          title_hi: res.data.title_hi,
          start_date: res.data.start_date,
          end_date: res.data.end_date,
          venue: res.data.venue,
          venue_hi: res.data.venue_hi,
        });
      })
      .catch(() => {
        // Fallback festival title remains slug.
      });
    return () => {
      active = false;
    };
  }, [slug]);

  // Single request via GET /api/v1/festivals/<slug>/payment-receipts/?status=VERIFIED[&village=...]
  // — intentionally zero N+1 /official/ calls.
  const loadBatch = React.useCallback(async () => {
    if (!slug) return;
    setLoading(true);
    setDenied(false);
    setError(null);

    try {
      const res = await orOffline(
        fetchFestivalPaymentReceipts(slug, {
          status: "VERIFIED",
          village: villageFilter || undefined,
        }),
      );
      if (res.status === 401 || res.status === 403) {
        setReceipts([]);
        setDenied(true);
        return;
      }
      if (!res.ok || !res.data) {
        setReceipts([]);
        setError(replyError(res, t("batchLoadError")));
        return;
      }
      setReceipts(res.data.results);
      if (!villageFilter) {
        setVillageOptions(collectVillages(res.data.results));
      }
    } catch {
      setReceipts([]);
      setError(t("batchLoadError"));
    } finally {
      setLoading(false);
    }
  }, [slug, villageFilter, t, replyError]);

  React.useEffect(() => {
    void loadBatch();
  }, [loadBatch]);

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

  const backHref = slug ? `/work/events/${slug}?tab=requests` : "/work";

  if (denied) {
    return (
      <div className="mx-auto max-w-xl px-4 py-10">
        <section
          role="alert"
          className="space-y-4 rounded-2xl border border-destructive/40 bg-card p-6 text-center"
        >
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-destructive/10 text-destructive">
            <Lock className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="font-heading text-xl font-bold text-foreground">
            {t("staffOnlyTitle")}
          </h1>
          <p className="text-base leading-relaxed text-muted-foreground">
            {t("staffOnlyBody")}
          </p>
          <Link
            href={slug ? `/events/${slug}` : "/"}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl border border-border px-5 text-base font-semibold text-foreground hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("backToEvent")}</span>
          </Link>
        </section>
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-4xl space-y-6 px-4 py-6 print:max-w-none print:space-y-0 print:px-0 print:py-0">
      <div className="space-y-4 print:hidden">
        <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
          <Link
            href={backHref}
            className="inline-flex min-h-12 items-center gap-2 rounded-xl px-2 text-base font-semibold text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <ArrowLeft className="h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("backToInbox")}</span>
          </Link>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              disabled={loading}
              onClick={() => void loadBatch()}
              className="min-h-12 text-base"
            >
              <RefreshCw
                className={cn("h-5 w-5 shrink-0", loading && "animate-spin")}
                aria-hidden="true"
              />
              <span>{t("retryButton")}</span>
            </Button>

            <Button
              type="button"
              disabled={loading || receipts.length === 0}
              onClick={() => window.print()}
              className="min-h-12 px-5 text-base font-bold"
            >
              <Printer className="h-5 w-5 shrink-0" aria-hidden="true" />
              <span>{t("printButton")}</span>
            </Button>
          </div>
        </div>

        <header className="space-y-1">
          <h1 className="font-heading text-2xl font-extrabold text-foreground">
            {t("batchTitle")}
          </h1>
          <p className="text-base text-muted-foreground">{t("batchSubtitle")}</p>
        </header>

        <div className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-4 sm:flex-row sm:flex-wrap sm:items-end sm:justify-between">
          <label className="block min-w-0 flex-1 space-y-1.5 sm:max-w-xs">
            <span className="text-base font-semibold text-foreground">
              {t("villageFilterLabel")}
            </span>
            <select
              value={villageFilter}
              onChange={(e) => setVillageFilter(e.target.value)}
              className="flex min-h-12 w-full rounded-xl border border-input bg-background px-3 text-base text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <option value="">{t("allVillages")}</option>
              {villageOptions.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {pick(locale, opt.label, opt.labelHi)}
                </option>
              ))}
            </select>
          </label>

          <div
            role="group"
            aria-label={t("languageLabel")}
            className="inline-flex rounded-xl border border-border bg-background p-1"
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
        </div>

        {!loading && !error ? (
          <p className="text-base font-semibold text-muted-foreground">
            {t("batchCountLabel", { count: receipts.length })}
          </p>
        ) : null}
      </div>

      {error ? (
        <div
          role="alert"
          className="rounded-xl border border-destructive/40 bg-destructive/10 p-4 text-base text-destructive print:hidden"
        >
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="space-y-4 print:hidden">
          <div className="h-64 animate-pulse rounded-2xl border border-border bg-secondary/50" />
          <div className="h-64 animate-pulse rounded-2xl border border-border bg-secondary/50" />
        </div>
      ) : receipts.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-center print:hidden">
          <p className="text-base font-semibold text-foreground">
            {t("batchEmptyTitle")}
          </p>
          <p className="mt-1 text-base text-muted-foreground">
            {t("batchEmptyBody")}
          </p>
        </div>
      ) : (
        <div className="space-y-6 print:space-y-0">
          {receipts.map((item, idx) => (
            <div
              key={item.id}
              className={cn(
                "break-inside-avoid",
                idx < receipts.length - 1 && "print:break-after-page",
              )}
            >
              <OfficialPaymentReceiptCard
                receipt={staffReceiptToCardData(item, festival)}
                langMode={langMode}
                labels={cardLabels}
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
