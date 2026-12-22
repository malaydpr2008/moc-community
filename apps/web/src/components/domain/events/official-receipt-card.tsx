import { DocumentHeader } from "@/components/domain/events/document-header";
import {
  Ban,
  Calendar,
  CheckCircle2,
  FileText,
  MapPin,
  ShieldCheck,
} from "lucide-react";

import { COMMUNITY_TIME_ZONE, formatDateRange } from "@/lib/events/dates";
import {
  formatBilingualLabel,
  type PrintLangMode,
} from "@/lib/events/print-share";
import { cn } from "@/lib/utils";

export type OfficialReceiptLangMode = PrintLangMode;

export type OfficialReceiptStatus = "VERIFIED" | "VOIDED";

export interface OfficialReceiptFestivalData {
  slug?: string;
  title: string;
  title_hi?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  venue?: string | null;
  venue_hi?: string | null;
}

export interface OfficialReceiptItemData {
  participant_name: string;
  participant_name_hi?: string | null;
  village_unit?: string | null;
  village_unit_hi?: string | null;
  module_name?: string | null;
  module_name_hi?: string | null;
  category_name?: string | null;
  category_name_hi?: string | null;
  fee_amount?: number | null;
}

/**
 * Privacy-safe Official Payment Receipt data shape matching
 * GET /api/v1/payment-receipts/<id>/official/ (no phone numbers, no raw image URLs).
 */
export interface OfficialReceiptCardData {
  id: string;
  reference_code: string;
  status: OfficialReceiptStatus;
  festival: OfficialReceiptFestivalData;
  verified_amount?: number | null;
  expected_total_fee: number;
  transaction_note?: string | null;
  verified_by_name?: string | null;
  verified_at?: string | null;
  voided_by_name?: string | null;
  voided_at?: string | null;
  void_reason?: string | null;
  items: OfficialReceiptItemData[];
}

/**
 * All UI headings, stamps, and labels must be supplied by the caller from
 * `en.json` / `hi.json` so translation parity stays centralized.
 */
export interface OfficialReceiptCardLabels {
  title: string;
  receiptCode: string;
  statusVerified: string;
  statusVoided: string;
  voidedBannerTitle: string;
  voidReason: string;
  voidedBy: string;
  voidedAt: string;
  itemsHeading: string;
  colParticipant: string;
  colVillage: string;
  colActivity: string;
  colCategory: string;
  colFee: string;
  freeLabel: string;
  noItems: string;
  expectedTotal: string;
  verifiedTotal: string;
  adjustedAmountNote?: string;
  transactionNote: string;
  verifiedBy: string;
  verifiedAt: string;
  staffFallback: string;
  footerNote?: string;
}

export interface OfficialPaymentReceiptCardProps {
  receipt: OfficialReceiptCardData;
  langMode: OfficialReceiptLangMode;
  labels: OfficialReceiptCardLabels;
  className?: string;
}

const PRINT_EXACT_STYLE = {
  printColorAdjust: "exact" as const,
  WebkitPrintColorAdjust: "exact" as const,
};

function formatInr(amount: number): string {
  const safe = Number.isFinite(amount) ? Math.max(0, Math.round(amount)) : 0;
  return `₹${safe.toLocaleString("en-IN")}`;
}

function formatTimestamp(
  iso: string | null | undefined,
  langMode: OfficialReceiptLangMode,
): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const tag = langMode === "hi" ? "hi-IN" : "en-IN";
  return new Intl.DateTimeFormat(tag, {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: COMMUNITY_TIME_ZONE,
  }).format(date);
}

function BilingualText({
  en,
  hi,
  langMode,
  stacked = false,
  secondaryClassName,
}: {
  en: string | null | undefined;
  hi: string | null | undefined;
  langMode: OfficialReceiptLangMode;
  stacked?: boolean;
  secondaryClassName?: string;
}) {
  const enTrim = (en ?? "").trim();
  const hiTrim = (hi ?? "").trim();

  if (!enTrim && !hiTrim) return <>—</>;

  if (langMode === "hi") {
    return hiTrim ? <span lang="hi">{hiTrim}</span> : <span lang="en">{enTrim}</span>;
  }

  if (langMode === "en") {
    return enTrim ? <span lang="en">{enTrim}</span> : <span lang="hi">{hiTrim}</span>;
  }

  if (enTrim && hiTrim && enTrim !== hiTrim) {
    if (stacked) {
      return (
        <span className="inline-flex flex-col">
          <span lang="en">{enTrim}</span>
          <span
            lang="hi"
            className={cn(
              "font-normal text-muted-foreground print:text-stone-700",
              secondaryClassName,
            )}
          >
            {hiTrim}
          </span>
        </span>
      );
    }
    return (
      <span>
        <span lang="en">{enTrim}</span>
        {" / "}
        <span lang="hi">{hiTrim}</span>
      </span>
    );
  }

  return enTrim ? <span lang="en">{enTrim}</span> : <span lang="hi">{hiTrim}</span>;
}

export function OfficialPaymentReceiptCard({
  receipt,
  langMode,
  labels,
  className,
}: OfficialPaymentReceiptCardProps) {
  const isVoided = receipt.status === "VOIDED";
  const expectedTotal = Math.max(0, Math.round(Number(receipt.expected_total_fee ?? 0)));
  const verifiedTotal =
    receipt.verified_amount === null || receipt.verified_amount === undefined
      ? expectedTotal
      : Math.max(0, Math.round(Number(receipt.verified_amount)));
  const isAmountAdjusted = verifiedTotal !== expectedTotal;

  const { start_date: startDate, end_date: endDate } = receipt.festival;
  const dateRangeLabel = formatBilingualLabel(
    formatDateRange("en", startDate, endDate),
    formatDateRange("hi", startDate, endDate),
    langMode,
  );
  const venueLabel = formatBilingualLabel(
    receipt.festival.venue,
    receipt.festival.venue_hi,
    langMode,
  );
  const verifiedAtText = formatTimestamp(receipt.verified_at, langMode);
  const voidedAtText = formatTimestamp(receipt.voided_at, langMode);
  const verifierName = (receipt.verified_by_name ?? "").trim() || labels.staffFallback;
  const voidedByName = (receipt.voided_by_name ?? "").trim();
  const voidReason = (receipt.void_reason ?? "").trim();
  const transactionNote = (receipt.transaction_note ?? "").trim();

  return (
    <article
      style={PRINT_EXACT_STYLE}
      className={cn(
        "relative w-full max-w-full overflow-hidden break-inside-avoid rounded-2xl border border-border bg-card text-base text-card-foreground shadow-sm",
        isVoided
          ? "border-t-4 border-t-red-700"
          : "border-t-4 border-t-emerald-700",
        "print:break-inside-avoid print:rounded-none print:border-2 print:border-stone-800 print:bg-white print:text-stone-950 print:shadow-none",
        isVoided
          ? "print:border-t-[6px] print:border-t-red-700"
          : "print:border-t-[6px] print:border-t-emerald-700",
        className,
      )}
    >
      {/* Diagonal watermark stamp when voided */}
      {isVoided ? (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-10 flex select-none items-center justify-center overflow-hidden p-4"
        >
          <span
            style={PRINT_EXACT_STYLE}
            className="-rotate-12 rounded-xl border-4 border-red-700/35 px-6 py-2 text-center text-3xl font-black uppercase tracking-widest text-red-700/20 sm:text-5xl print:border-red-700/45 print:text-red-700/25"
          >
            {labels.statusVoided}
          </span>
        </div>
      ) : null}

      {/* Unmistakable VOID / REVOKED banner */}
      {isVoided ? (
        <div
          role="alert"
          style={PRINT_EXACT_STYLE}
          className="relative z-20 space-y-1.5 border-b-2 border-red-700 bg-red-50 px-4 py-3 text-red-950 sm:px-6 dark:bg-red-950/60 dark:text-red-100 print:bg-red-50 print:text-red-950 print:py-2"
        >
          <div className="flex flex-wrap items-center gap-2 font-bold">
            <Ban className="h-5 w-5 shrink-0 text-red-700 dark:text-red-300 print:text-red-700" aria-hidden="true" />
            <span className="uppercase tracking-wide">{labels.statusVoided}</span>
          </div>
          <p className="text-base font-medium leading-snug">
            {labels.voidedBannerTitle}
          </p>
          {voidReason ? (
            <p className="break-words text-base leading-snug">
              <span className="font-semibold">{labels.voidReason}:</span>{" "}
              {voidReason}
            </p>
          ) : null}
          {voidedByName || voidedAtText ? (
            <p className="flex flex-wrap gap-x-4 gap-y-0.5 text-base leading-snug">
              {voidedByName ? (
                <span>
                  <span className="font-semibold">{labels.voidedBy}:</span>{" "}
                  {voidedByName}
                </span>
              ) : null}
              {voidedAtText ? (
                <span className="tabular-nums">
                  <span className="font-semibold">{labels.voidedAt}:</span>{" "}
                  {voidedAtText}
                </span>
              ) : null}
            </p>
          ) : null}
        </div>
      ) : null}

      <div className="relative z-0 space-y-5 p-4 sm:p-6 print:space-y-3 print:p-5">
        {/* Header: Festival details + Reference Code + Status Stamp */}
        <header className="flex flex-col gap-4 border-b border-border pb-4 sm:flex-row sm:items-start sm:justify-between print:flex-row print:items-start print:justify-between print:border-stone-400 print:pb-3">
          <div className="min-w-0 space-y-1.5">
            <DocumentHeader
              slug={receipt.festival.slug}
              lang={langMode}
              variant="line"
              className="text-base print:text-stone-950"
            />
            <p className="text-base font-semibold uppercase tracking-wide text-muted-foreground print:text-xs print:text-stone-600">
              {labels.title}
            </p>
            <h2 className="break-words text-xl font-extrabold leading-tight text-foreground sm:text-2xl print:text-xl print:text-stone-950">
              <BilingualText
                en={receipt.festival.title}
                hi={receipt.festival.title_hi}
                langMode={langMode}
                stacked={langMode === "both"}
                secondaryClassName="text-base font-bold sm:text-lg print:text-base"
              />
            </h2>
            {dateRangeLabel || venueLabel ? (
              <div className="flex flex-wrap gap-x-4 gap-y-1 pt-0.5 text-base text-muted-foreground print:text-sm print:text-stone-700">
                {dateRangeLabel ? (
                  <span className="inline-flex items-center gap-1.5 break-words">
                    <Calendar className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{dateRangeLabel}</span>
                  </span>
                ) : null}
                {venueLabel ? (
                  <span className="inline-flex items-center gap-1.5 break-words">
                    <MapPin className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>{venueLabel}</span>
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>

          <div className="flex shrink-0 flex-col items-start gap-2 sm:items-end print:items-end">
            {/* Status Stamp */}
            <div
              style={PRINT_EXACT_STYLE}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg border-2 px-3 py-1.5 text-base font-black uppercase tracking-wider",
                isVoided
                  ? "border-red-700 bg-red-50 text-red-800 dark:border-red-500 dark:bg-red-950/60 dark:text-red-200 print:border-red-700 print:bg-red-50 print:text-red-800"
                  : "border-emerald-700 bg-emerald-50 text-emerald-800 dark:border-emerald-500 dark:bg-emerald-950/60 dark:text-emerald-200 print:border-emerald-700 print:bg-emerald-50 print:text-emerald-800",
              )}
            >
              {isVoided ? (
                <Ban className="h-5 w-5 shrink-0" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="h-5 w-5 shrink-0" aria-hidden="true" />
              )}
              <span>{isVoided ? labels.statusVoided : labels.statusVerified}</span>
            </div>

            {/* Reference code */}
            <div className="rounded-lg border border-border bg-secondary/50 px-3 py-1.5 sm:text-right print:border-stone-400 print:bg-stone-100 print:text-right">
              <p className="text-base text-muted-foreground print:text-xs print:text-stone-600">
                {labels.receiptCode}
              </p>
              <p className="font-mono text-lg font-extrabold tracking-wide text-foreground tabular-nums print:text-base print:text-stone-950">
                {receipt.reference_code}
              </p>
            </div>
          </div>
        </header>

        {/* Itemized Covered Participants & Activities */}
        <section className="space-y-3 print:space-y-2">
          <h3 className="text-base font-bold text-foreground print:text-sm print:text-stone-900">
            {labels.itemsHeading}
          </h3>

          {receipt.items.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border p-4 text-center text-base text-muted-foreground print:border-stone-400 print:text-stone-700">
              {labels.noItems}
            </p>
          ) : (
            <>
              {/* Mobile card layout (<640px) — zero horizontal overflow at 360px */}
              <ul className="space-y-2.5 sm:hidden print:hidden">
                {receipt.items.map((item, idx) => {
                  const fee = Math.max(0, Math.round(Number(item.fee_amount ?? 0)));
                  const hasVillage = Boolean(
                    (item.village_unit ?? "").trim() || (item.village_unit_hi ?? "").trim(),
                  );
                  const hasActivity = Boolean(
                    (item.module_name ?? "").trim() || (item.module_name_hi ?? "").trim(),
                  );
                  const hasCategory = Boolean(
                    (item.category_name ?? "").trim() || (item.category_name_hi ?? "").trim(),
                  );

                  return (
                    <li
                      key={`${receipt.id}-card-${idx}`}
                      className="space-y-1.5 rounded-xl border border-border bg-secondary/25 p-3 text-base"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="break-words font-bold text-foreground">
                            <BilingualText
                              en={item.participant_name}
                              hi={item.participant_name_hi}
                              langMode={langMode}
                              stacked={langMode === "both"}
                            />
                          </p>
                          {hasVillage ? (
                            <p className="break-words text-base text-muted-foreground">
                              <BilingualText
                                en={item.village_unit}
                                hi={item.village_unit_hi}
                                langMode={langMode}
                              />
                            </p>
                          ) : null}
                        </div>
                        <span
                          className={cn(
                            "shrink-0 font-bold tabular-nums",
                            isVoided
                              ? "text-muted-foreground line-through"
                              : "text-foreground",
                          )}
                        >
                          {fee > 0 ? formatInr(fee) : labels.freeLabel}
                        </span>
                      </div>

                      {hasActivity || hasCategory ? (
                        <div className="space-y-0.5 border-t border-border/70 pt-1.5 text-base">
                          {hasActivity ? (
                            <p className="break-words text-foreground">
                              <span className="font-semibold text-muted-foreground">
                                {labels.colActivity}:
                              </span>{" "}
                              <BilingualText
                                en={item.module_name}
                                hi={item.module_name_hi}
                                langMode={langMode}
                              />
                            </p>
                          ) : null}
                          {hasCategory ? (
                            <p className="break-words text-foreground">
                              <span className="font-semibold text-muted-foreground">
                                {labels.colCategory}:
                              </span>{" "}
                              <BilingualText
                                en={item.category_name}
                                hi={item.category_name_hi}
                                langMode={langMode}
                              />
                            </p>
                          ) : null}
                        </div>
                      ) : null}
                    </li>
                  );
                })}
              </ul>

              {/* Tablet, Desktop & Print table layout */}
              <div className="hidden overflow-hidden rounded-xl border border-border sm:block print:block print:rounded-none print:border-stone-800">
                <table className="w-full table-fixed border-collapse text-left text-base print:text-sm">
                  <thead>
                    <tr className="border-b border-border bg-secondary/60 text-foreground print:border-stone-800 print:bg-stone-100 print:text-stone-950">
                      <th className="w-[26%] border-r border-border px-3 py-2 font-bold print:border-stone-400 print:px-2 print:py-1.5">
                        {labels.colParticipant}
                      </th>
                      <th className="w-[18%] border-r border-border px-3 py-2 font-bold print:border-stone-400 print:px-2 print:py-1.5">
                        {labels.colVillage}
                      </th>
                      <th className="w-[24%] border-r border-border px-3 py-2 font-bold print:border-stone-400 print:px-2 print:py-1.5">
                        {labels.colActivity}
                      </th>
                      <th className="w-[18%] border-r border-border px-3 py-2 font-bold print:border-stone-400 print:px-2 print:py-1.5">
                        {labels.colCategory}
                      </th>
                      <th className="w-[14%] px-3 py-2 text-right font-bold print:px-2 print:py-1.5">
                        {labels.colFee}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {receipt.items.map((item, idx) => {
                      const fee = Math.max(0, Math.round(Number(item.fee_amount ?? 0)));
                      return (
                        <tr
                          key={`${receipt.id}-row-${idx}`}
                          className="break-inside-avoid border-b border-border last:border-b-0 print:break-inside-avoid print:border-stone-400"
                        >
                          <td className="break-words border-r border-border px-3 py-2 font-semibold align-top print:border-stone-400 print:px-2 print:py-1.5">
                            <BilingualText
                              en={item.participant_name}
                              hi={item.participant_name_hi}
                              langMode={langMode}
                              stacked={langMode === "both"}
                            />
                          </td>
                          <td className="break-words border-r border-border px-3 py-2 align-top print:border-stone-400 print:px-2 print:py-1.5">
                            <BilingualText
                              en={item.village_unit}
                              hi={item.village_unit_hi}
                              langMode={langMode}
                              stacked={langMode === "both"}
                            />
                          </td>
                          <td className="break-words border-r border-border px-3 py-2 align-top print:border-stone-400 print:px-2 print:py-1.5">
                            <BilingualText
                              en={item.module_name}
                              hi={item.module_name_hi}
                              langMode={langMode}
                              stacked={langMode === "both"}
                            />
                          </td>
                          <td className="break-words border-r border-border px-3 py-2 align-top print:border-stone-400 print:px-2 print:py-1.5">
                            <BilingualText
                              en={item.category_name}
                              hi={item.category_name_hi}
                              langMode={langMode}
                              stacked={langMode === "both"}
                            />
                          </td>
                          <td
                            className={cn(
                              "whitespace-nowrap px-3 py-2 text-right font-semibold tabular-nums align-top print:px-2 print:py-1.5",
                              isVoided && "text-muted-foreground line-through print:text-stone-500",
                            )}
                          >
                            {fee > 0 ? formatInr(fee) : labels.freeLabel}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>

        {/* Totals & Transaction Note */}
        <section className="grid gap-4 sm:grid-cols-[1fr_auto] sm:items-end print:grid-cols-[1fr_auto] print:items-end">
          <div className="min-w-0">
            {transactionNote ? (
              <div className="rounded-xl border border-border bg-secondary/30 p-3 print:rounded-none print:border-stone-400 print:bg-stone-50 print:p-2">
                <p className="flex items-center gap-1.5 text-base font-semibold text-muted-foreground print:text-xs print:text-stone-600">
                  <FileText className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{labels.transactionNote}</span>
                </p>
                <p className="mt-1 whitespace-pre-wrap break-words text-base text-foreground print:text-sm print:text-stone-900">
                  {transactionNote}
                </p>
              </div>
            ) : null}
          </div>

          <div
            style={PRINT_EXACT_STYLE}
            className={cn(
              "space-y-1.5 rounded-xl border-2 px-4 py-3 sm:min-w-[240px] print:rounded-none print:px-3 print:py-2",
              isVoided
                ? "border-red-300 bg-red-50/60 dark:border-red-800 dark:bg-red-950/30 print:border-red-700 print:bg-red-50"
                : "border-emerald-300 bg-emerald-50/60 dark:border-emerald-800 dark:bg-emerald-950/30 print:border-emerald-700 print:bg-emerald-50",
            )}
          >
            {expectedTotal > 0 || isAmountAdjusted ? (
              <div className="flex items-baseline justify-between gap-4 text-base text-muted-foreground print:text-sm print:text-stone-700">
                <span>{labels.expectedTotal}</span>
                <span className="font-semibold tabular-nums">
                  {formatInr(expectedTotal)}
                </span>
              </div>
            ) : null}

            <div className="flex items-baseline justify-between gap-4 border-t border-border/70 pt-1.5 first:border-t-0 first:pt-0 print:border-stone-400">
              <span className="text-base font-bold text-foreground print:text-sm print:text-stone-950">
                {labels.verifiedTotal}
              </span>
              <span
                className={cn(
                  "text-2xl font-extrabold tabular-nums print:text-xl",
                  isVoided
                    ? "text-red-800 line-through dark:text-red-300 print:text-red-800"
                    : "text-emerald-900 dark:text-emerald-200 print:text-emerald-900",
                )}
              >
                {formatInr(verifiedTotal)}
              </span>
            </div>

            {isAmountAdjusted && labels.adjustedAmountNote ? (
              <p className="text-base font-medium text-amber-900 dark:text-amber-200 print:text-xs print:text-stone-700">
                {labels.adjustedAmountNote}
              </p>
            ) : null}
          </div>
        </section>

        {/* Verifier metadata footer */}
        <footer className="flex flex-col gap-2 border-t border-border pt-3 text-base text-muted-foreground sm:flex-row sm:items-center sm:justify-between print:flex-row print:items-center print:justify-between print:border-stone-400 print:pt-2 print:text-sm print:text-stone-700">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <span className="inline-flex items-center gap-1.5 text-foreground print:text-stone-950">
              <ShieldCheck
                className={cn(
                  "h-4 w-4 shrink-0",
                  isVoided
                    ? "text-red-700 print:text-red-700"
                    : "text-emerald-700 print:text-emerald-700",
                )}
                aria-hidden="true"
              />
              <span className="font-semibold">{labels.verifiedBy}:</span>{" "}
              <span className="break-words">{verifierName}</span>
            </span>
            {verifiedAtText ? (
              <span className="tabular-nums">
                <span className="font-semibold text-foreground print:text-stone-950">
                  {labels.verifiedAt}:
                </span>{" "}
                {verifiedAtText}
              </span>
            ) : null}
          </div>

          {labels.footerNote ? (
            <p className="text-base text-muted-foreground sm:text-right print:text-right print:text-xs print:text-stone-600">
              {labels.footerNote}
            </p>
          ) : null}
        </footer>
      </div>
    </article>
  );
}
