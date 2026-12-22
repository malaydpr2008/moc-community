"use client";

import { DocumentHeader } from "@/components/domain/events/document-header";
import {
  ArrowLeft,
  Check,
  Copy,
  Printer,
  ShieldAlert,
  WifiOff,
} from "lucide-react";
import { createTranslator, useLocale, useTranslations } from "next-intl";
import * as React from "react";

import { Button } from "@/components/ui/button";
import type { PrintMessages } from "@/i18n/print-messages";
import { Link } from "@/i18n/routing";
import { formatDateRange } from "@/lib/events/dates";
import {
  formatBilingualLabel,
  formatWhatsAppVerificationNotice,
  groupRowsForPublicPrint,
  groupRowsForStaffPrint,
  verificationDeadline,
  type PrintLangMode,
  type PrintViewMode,
  type PublicPrintRow,
  type StaffPrintRow,
} from "@/lib/events/print-share";
import {
  fetchParticipantSheet,
  type ParticipantSheetResponse,
} from "@/lib/events/sheet-api";
import { getMeta } from "@/lib/offline/sync-client";
import { cn } from "@/lib/utils";

function publicSheetCacheKey(festivalSlug: string): string {
  return `participant_sheet_public:${festivalSlug}:*:*`;
}

function stripOfflineSheet(
  response: ParticipantSheetResponse,
): ParticipantSheetResponse {
  return {
    festival: {
      id: response.festival.id,
      slug: response.festival.slug,
      title: response.festival.title,
      title_hi: response.festival.title_hi,
      status: response.festival.status,
      start_date: response.festival.start_date ?? null,
      end_date: response.festival.end_date ?? null,
      venue: response.festival.venue ?? "",
      venue_hi: response.festival.venue_hi ?? "",
      entries_close_at: response.festival.entries_close_at ?? null,
      public_intake_open: response.festival.public_intake_open,
      fee_billing_basis: response.festival.fee_billing_basis,
      fee_instructions: response.festival.fee_instructions,
      fee_instructions_hi: response.festival.fee_instructions_hi,
      payment_mode: response.festival.payment_mode,
      nominations_open: Boolean(response.festival.nominations_open),
      nominations_close_at: response.festival.nominations_close_at ?? null,
    },
    is_staff_view: false,
    can_direct_edit: false,
    counts: response.counts,
    filters: response.filters,
    rows: response.rows.map((row) => ({
      registration_id: row.registration_id,
      module_id: row.module_id,
      module_slug: row.module_slug,
      activity_name: row.activity_name,
      activity_name_hi: row.activity_name_hi,
      play_format: row.play_format,
      group_label: row.group_label,
      age_tier: row.age_tier,
      category_id: row.category_id,
      category_name: row.category_name,
      category_name_hi: row.category_name_hi,
      entry_type: row.entry_type,
      player_name: row.player_name,
      player_name_hi: row.player_name_hi ?? "",
      partner_team: row.needs_partner ? "" : row.partner_team,
      partner_team_hi: row.needs_partner ? "" : (row.partner_team_hi ?? ""),
      village_unit: row.village_unit,
      village_unit_hi: row.village_unit_hi ?? "",
      status: row.status,
      status_label: row.status_label,
      seed_number: row.seed_number,
      entry_fee_amount: row.entry_fee_amount ?? 0,
      effective_fee_billing_basis:
        row.effective_fee_billing_basis ??
        response.festival.fee_billing_basis ??
        "PER_ACTIVITY",
      needs_partner: row.needs_partner,
      is_locked_for_draw: row.is_locked_for_draw,
      pending_edits_count: row.pending_edits_count,
      public_intake_responses: Array.isArray(row.public_intake_responses)
        ? row.public_intake_responses.map((item) => ({
            key: item.key,
            label: item.label,
            label_hi: item.label_hi,
            value: item.value,
            value_label: item.value_label ?? "",
            value_label_hi: item.value_label_hi ?? "",
          }))
        : [],
      members: row.members.map((m) => ({
        member_id: m.member_id,
        team_member_id: m.team_member_id ?? null,
        display_name: m.display_name,
        display_name_hi: m.display_name_hi ?? "",
        village_unit: m.village_unit ?? "",
        village_unit_hi: m.village_unit_hi ?? "",
        is_unclaimed_guest: Boolean(m.is_unclaimed_guest),
        is_current_user: false,
        has_my_pending_claim: false,
      })),
    })),
  };
}

function isStaffRow(
  row: PublicPrintRow | StaffPrintRow,
  mode: PrintViewMode,
): row is StaffPrintRow {
  return mode === "staff";
}

export function ParticipantPrintView({
  festivalSlug,
  mode,
  messages,
}: {
  festivalSlug: string;
  mode: PrintViewMode;
  messages: PrintMessages;
}) {
  const t = useTranslations("participantPrint");
  const locale = useLocale();

  const [data, setData] = React.useState<ParticipantSheetResponse | null>(null);
  const [loading, setLoading] = React.useState(true);
  const [error, setError] = React.useState<string | null>(null);
  const [isOfflineData, setIsOfflineData] = React.useState(false);

  const [langMode, setLangMode] = React.useState<PrintLangMode>("both");
  const [moduleFilter, setModuleFilter] = React.useState("");
  const [categoryFilter, setCategoryFilter] = React.useState("");
  const [copied, setCopied] = React.useState(false);
  const [copyError, setCopyError] = React.useState<string | null>(null);
  const [generatedAt] = React.useState(() => new Date());

  // Everything on the paper follows the chosen print language; the toolbar follows the site's.
  const translators = React.useMemo(
    () => ({
      en: createTranslator({ locale: "en", messages: messages.en }),
      hi: createTranslator({ locale: "hi", messages: messages.hi }),
    }),
    [messages],
  );
  const p = (key: keyof PrintMessages["en"], values?: Record<string, string | number>) =>
    formatBilingualLabel(translators.en(key, values), translators.hi(key, values), langMode);
  const printedTime = (tag: string) =>
    generatedAt.toLocaleString(tag, {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });

  const loadData = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    setIsOfflineData(false);

    const tryPublicOfflineFallback = async (fallbackMsg: string) => {
      if (mode === "staff") {
        setError(fallbackMsg);
        return;
      }
      const cached = await getMeta<ParticipantSheetResponse | null>(
        publicSheetCacheKey(festivalSlug),
        null,
      );
      if (cached && Array.isArray(cached.rows)) {
        setData(stripOfflineSheet(cached));
        setIsOfflineData(true);
      } else {
        setError(t("offlineEmpty"));
      }
    };

    try {
      const res = await fetchParticipantSheet(festivalSlug);
      if (res.ok && res.data) {
        if (mode === "staff" && !res.data.is_staff_view) {
          setData(null);
          setError("staff_only");
          return;
        }
        setData(mode === "public" ? stripOfflineSheet(res.data) : res.data);
        return;
      }
      if (
        mode === "staff" &&
        (res.status === 401 || res.status === 403)
      ) {
        setData(null);
        setError("staff_only");
        return;
      }
      if (
        mode === "public" &&
        ((typeof navigator !== "undefined" && !navigator.onLine) ||
          res.status === 0 ||
          res.status >= 500)
      ) {
        await tryPublicOfflineFallback(res.error || t("loadError"));
        return;
      }
      setError(res.error || t("loadError"));
    } catch {
      await tryPublicOfflineFallback(t("loadError"));
    } finally {
      setLoading(false);
    }
  }, [festivalSlug, mode, t]);

  React.useEffect(() => {
    void loadData();
  }, [loadData]);

  const categoryOptions = React.useMemo(() => {
    const all = data?.filters.categories ?? [];
    if (!moduleFilter) return all;
    const act = data?.filters.activities.find(
      (a) => a.id === moduleFilter || a.slug === moduleFilter,
    );
    return act ? all.filter((c) => c.module_id === act.id) : all;
  }, [data, moduleFilter]);

  const groups = React.useMemo(() => {
    if (!data) return [];
    if (mode === "staff" && data.is_staff_view) {
      return groupRowsForStaffPrint(data.rows, {
        moduleFilter,
        categoryFilter,
      });
    }
    return groupRowsForPublicPrint(data.rows, {
      moduleFilter,
      categoryFilter,
    });
  }, [data, mode, moduleFilter, categoryFilter]);

  const totalEntries = React.useMemo(
    () => groups.reduce((sum, g) => sum + g.total_rows, 0),
    [groups],
  );

  const hasAnyPaidFee = React.useMemo(
    () => Boolean(data?.rows.some((r) => (r.entry_fee_amount ?? 0) > 0)),
    [data],
  );

  const formatPaymentLabel = (status: string): string => {
    switch (status) {
      case "FREE":
        return p("paymentFree");
      case "VERIFIED":
        return p("paymentVerified");
      case "PENDING":
        return p("paymentPending");
      case "REJECTED":
        return p("paymentRejected");
      default:
        return p("paymentUnverified");
    }
  };

  const handleCopyWhatsApp = async () => {
    if (!data) return;
    setCopyError(null);
    const origin =
      typeof window !== "undefined" ? window.location.origin : "";
    const listUrl = `${origin}/${locale}/events/${encodeURIComponent(festivalSlug)}/participants`;
    const registerUrl = data.festival.public_intake_open
      ? `${origin}/${locale}/events/${encodeURIComponent(festivalSlug)}/register`
      : undefined;
    const deadline = verificationDeadline(data.festival);
    const text = formatWhatsAppVerificationNotice({
      festival: data.festival,
      totalEntries,
      listUrl,
      registerUrl,
      mode: langMode,
      deadlineLabel: deadline?.en,
      deadlineLabelHi: deadline?.hi,
    });
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopyError(t("copyError"));
    }
  };

  if (loading) {
    return (
      <div className="mx-auto max-w-5xl space-y-4 p-4 sm:p-6">
        <div className="h-12 animate-pulse rounded-xl bg-secondary/60" />
        <div className="h-64 animate-pulse rounded-xl bg-secondary/40" />
        <p className="text-base text-muted-foreground">{t("loading")}</p>
      </div>
    );
  }

  if (error === "staff_only") {
    return (
      <div className="mx-auto max-w-2xl space-y-4 p-6">
        <div className="space-y-3 rounded-2xl border border-destructive/40 bg-destructive/10 p-6 text-foreground">
          <div className="flex items-center gap-3 text-destructive">
            <ShieldAlert className="h-6 w-6 shrink-0" aria-hidden="true" />
            <h1 className="text-xl font-bold">{t("staffOnlyTitle")}</h1>
          </div>
          <p className="text-base leading-relaxed">{t("staffOnlyBody")}</p>
          <Button asChild variant="outline" className="min-h-12 text-base">
            <Link
              href={`/events/${encodeURIComponent(festivalSlug)}/participants`}
            >
              <ArrowLeft className="h-5 w-5" aria-hidden="true" />
              {t("backToSheet")}
            </Link>
          </Button>
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 p-6 text-center">
        <p className="text-base text-foreground">{error || t("loadError")}</p>
        <Button
          type="button"
          variant="outline"
          onClick={() => void loadData()}
          className="min-h-12 text-base"
        >
          {t("retry")}
        </Button>
      </div>
    );
  }

  const festivalTitle = formatBilingualLabel(
    data.festival.title,
    data.festival.title_hi,
    langMode,
  );
  const { start_date: startDate, end_date: endDate } = data.festival;
  const whenAndWhere = [
    formatBilingualLabel(
      formatDateRange("en", startDate, endDate),
      formatDateRange("hi", startDate, endDate),
      langMode,
    ),
    formatBilingualLabel(data.festival.venue, data.festival.venue_hi, langMode),
  ].filter(Boolean);

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 sm:p-6 print:max-w-none print:space-y-4 print:p-0">
      {/* Screen-only controls toolbar */}
      <div className="space-y-4 rounded-2xl border border-border bg-card p-4 print:hidden">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button asChild variant="ghost" className="min-h-12 text-base">
            <Link
              href={
                mode === "staff"
                  ? `/work/events/${encodeURIComponent(festivalSlug)}`
                  : `/events/${encodeURIComponent(festivalSlug)}/participants`
              }
            >
              <ArrowLeft className="h-5 w-5" aria-hidden="true" />
              {mode === "staff" ? t("backToEvent") : t("backToSheet")}
            </Link>
          </Button>

          <div className="flex flex-wrap items-center gap-2">
            {mode === "public" ? (
              <Button
                type="button"
                variant="outline"
                onClick={() => void handleCopyWhatsApp()}
                className="min-h-12 text-base"
              >
                {copied ? (
                  <>
                    <Check className="h-5 w-5" aria-hidden="true" />
                    {t("copiedWhatsApp")}
                  </>
                ) : (
                  <>
                    <Copy className="h-5 w-5" aria-hidden="true" />
                    {t("copyWhatsApp")}
                  </>
                )}
              </Button>
            ) : null}
            <Button
              type="button"
              onClick={() => window.print()}
              className="min-h-12 text-base"
            >
              <Printer className="h-5 w-5" aria-hidden="true" />
              {t("printButton")}
            </Button>
          </div>
        </div>

        {copyError ? (
          <p role="alert" className="text-base text-destructive">
            {copyError}
          </p>
        ) : null}

        {isOfflineData ? (
          <div
            role="status"
            className="flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 p-3 text-base text-amber-950"
          >
            <WifiOff className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <span>{t("offlineBanner")}</span>
          </div>
        ) : null}

        <div className="grid gap-3 sm:grid-cols-3">
          <div className="space-y-1">
            <span className="text-base font-semibold text-foreground">
              {t("languageLabel")}
            </span>
            <div
              role="group"
              aria-label={t("languageLabel")}
              className="grid grid-cols-3 rounded-xl border border-border bg-secondary p-1"
            >
              {(["en", "hi", "both"] as PrintLangMode[]).map((opt) => (
                <button
                  key={opt}
                  type="button"
                  aria-pressed={langMode === opt}
                  onClick={() => setLangMode(opt)}
                  className={cn(
                    "min-h-12 rounded-lg px-2 text-base font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                    langMode === opt
                      ? "bg-card text-foreground shadow-xs"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {opt === "en"
                    ? t("langEn")
                    : opt === "hi"
                      ? t("langHi")
                      : t("langBoth")}
                </button>
              ))}
            </div>
          </div>

          <label className="space-y-1 text-base">
            <span className="font-semibold text-foreground">
              {t("filterActivity")}
            </span>
            <select
              value={moduleFilter}
              onChange={(e) => {
                setModuleFilter(e.target.value);
                setCategoryFilter("");
              }}
              className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground"
            >
              <option value="">{t("allActivities")}</option>
              {data.filters.activities.map((act) => (
                <option key={act.id} value={act.id}>
                  {formatBilingualLabel(act.name, act.name_hi, langMode)}
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-base">
            <span className="font-semibold text-foreground">
              {t("filterCategory")}
            </span>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="flex min-h-12 w-full rounded-lg border border-input bg-background px-3 py-2 text-base text-foreground"
            >
              <option value="">{t("allCategories")}</option>
              {categoryOptions.map((cat) => (
                <option key={cat.id} value={cat.id}>
                  {formatBilingualLabel(cat.name, cat.name_hi, langMode)}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {/* Printable Header */}
      <header className="space-y-1 border-b-2 border-foreground pb-3 text-foreground print:pb-2">
        <DocumentHeader slug={festivalSlug} lang={langMode} />
        <h1 className="text-2xl font-extrabold print:text-xl">
          {festivalTitle} —{" "}
          {mode === "staff" ? p("staffTitle") : p("publicTitle")}
        </h1>
        {whenAndWhere.length > 0 ? (
          <p className="text-base font-semibold print:text-sm">{whenAndWhere.join(" · ")}</p>
        ) : null}
        <p className="text-base text-muted-foreground print:hidden">
          {mode === "staff" ? p("staffSubtitle") : p("publicSubtitle")}
        </p>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-base font-medium print:text-sm">
          <span>{p("totalEntries", { count: totalEntries })}</span>
          <span>
            {formatBilingualLabel(
              translators.en("printedAt", { time: printedTime("en-IN") }),
              translators.hi("printedAt", { time: printedTime("hi-IN") }),
              langMode,
            )}
          </span>
        </div>
      </header>

      {/* Grouped Activity -> Category Printable Sections */}
      {groups.length === 0 ? (
        <p className="rounded-xl border border-dashed border-border p-6 text-center text-base text-muted-foreground">
          {p("emptyList")}
        </p>
      ) : (
        <div className="space-y-8 print:space-y-0">
          {groups.map((activity, actIdx) => {
            const actLabel = formatBilingualLabel(
              activity.activity_name,
              activity.activity_name_hi,
              langMode,
            );
            return (
              <section
                key={activity.module_id}
                className={cn(
                  "space-y-6 print:space-y-4",
                  actIdx > 0 && "print:break-before-page",
                )}
              >
                <div className="space-y-4">
                  {activity.categories.map((category, catIdx) => {
                    const catLabel = formatBilingualLabel(
                      category.category_name,
                      category.category_name_hi,
                      langMode,
                    );
                    return (
                      <div
                        key={category.category_id}
                        className={cn(
                          "space-y-2 rounded-xl border border-border bg-card p-4 print:rounded-none print:border-0 print:bg-white print:p-0",
                          catIdx > 0 && "print:break-before-page print:pt-2",
                        )}
                      >
                        <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-border pb-2 print:border-foreground">
                          <h2 className="text-lg font-bold text-foreground print:text-base">
                            {actLabel} — {catLabel}
                          </h2>
                          <span className="text-base text-muted-foreground print:text-sm print:text-foreground">
                            {p("categoryCount", { count: category.rows.length })}
                          </span>
                        </div>

                        <div className="overflow-x-auto print:overflow-visible">
                          <table className="w-full border-collapse text-left text-base print:text-xs">
                            <thead>
                              <tr className="border-b border-border bg-secondary/50 print:border-foreground print:bg-transparent">
                                <th className="w-12 border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                  {p("colSerial")}
                                </th>
                                <th className="border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                  {p("colPlayerName")}
                                </th>
                                <th className="border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                  {p("colPartnerTeam")}
                                </th>
                                <th className="border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                  {p("colVillage")}
                                </th>
                                {mode === "public" && hasAnyPaidFee ? (
                                  <th className="border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                    {p("colFee")}
                                  </th>
                                ) : null}
                                {mode === "public" ? (
                                  <th className="border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                    {p("colDetails")}
                                  </th>
                                ) : (
                                  <>
                                    <th className="border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                      {p("colFatherSpouse")}
                                    </th>
                                    <th className="border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                      {p("colPhone")}
                                    </th>
                                    <th className="border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                      {p("colPayment")}
                                    </th>
                                    <th className="min-w-[110px] border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                      {p("colCashReceipt")}
                                    </th>
                                    <th className="min-w-[70px] border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                      {p("colPresent")}
                                    </th>
                                    <th className="min-w-[110px] border border-border px-2 py-2 font-bold print:border-foreground print:py-1">
                                      {p("colSignature")}
                                    </th>
                                  </>
                                )}
                              </tr>
                            </thead>
                            <tbody>
                              {category.rows.map((row) => {
                                const playerLabel = formatBilingualLabel(
                                  row.player_name,
                                  row.player_name_hi,
                                  langMode,
                                );
                                const partnerLabel = row.needs_partner
                                  ? p("lookingForPartner")
                                  : formatBilingualLabel(
                                      row.partner_team,
                                      row.partner_team_hi,
                                      langMode,
                                    );
                                const villageLabel = formatBilingualLabel(
                                  row.village_unit,
                                  row.village_unit_hi,
                                  langMode,
                                );
                                const publicDetails = (
                                  row.public_intake_responses ?? []
                                )
                                  .map((item) => {
                                    const label = formatBilingualLabel(
                                      item.label,
                                      item.label_hi,
                                      langMode,
                                    );
                                    const value =
                                      formatBilingualLabel(
                                        item.value_label,
                                        item.value_label_hi,
                                        langMode,
                                      ) || item.value;
                                    return `${label}: ${value}`;
                                  })
                                  .join("; ");

                                return (
                                  <tr
                                    key={row.registration_id}
                                    className="break-inside-avoid print:break-inside-avoid"
                                  >
                                    <td className="border border-border px-2 py-2 print:border-foreground print:py-1.5">
                                      {row.serial_no}
                                    </td>
                                    <td className="border border-border px-2 py-2 font-semibold print:border-foreground print:py-1.5">
                                      {playerLabel}
                                    </td>
                                    <td className="border border-border px-2 py-2 print:border-foreground print:py-1.5">
                                      {partnerLabel || "—"}
                                    </td>
                                    <td className="border border-border px-2 py-2 print:border-foreground print:py-1.5">
                                      {villageLabel || "—"}
                                    </td>
                                    {mode === "public" && hasAnyPaidFee ? (
                                      <td className="whitespace-nowrap border border-border px-2 py-2 print:border-foreground print:py-1.5">
                                        {row.entry_fee_amount <= 0
                                          ? p("freeLabel")
                                          : p("feeAmount", {
                                              amount: row.entry_fee_amount,
                                            })}
                                      </td>
                                    ) : null}
                                    {mode === "public" ? (
                                      <td className="border border-border px-2 py-2 print:border-foreground print:py-1.5">
                                        {publicDetails || "—"}
                                      </td>
                                    ) : isStaffRow(row, mode) ? (
                                      <>
                                        <td className="border border-border px-2 py-2 print:border-foreground print:py-1.5">
                                          {row.father_or_spouse_name || "—"}
                                        </td>
                                        <td className="whitespace-nowrap border border-border px-2 py-2 print:border-foreground print:py-1.5">
                                          {row.phone || "—"}
                                        </td>
                                        <td className="whitespace-nowrap border border-border px-2 py-2 print:border-foreground print:py-1.5">
                                          {formatPaymentLabel(row.payment_status)}
                                          {row.payment_status !== "FREE" &&
                                          row.fee_due > 0
                                            ? ` (${p("dueAmount", { amount: row.fee_due })})`
                                            : ""}
                                        </td>
                                        <td className="h-10 border border-border px-2 py-2 print:border-foreground" />
                                        <td className="h-10 border border-border px-2 py-2 print:border-foreground" />
                                        <td className="h-10 border border-border px-2 py-2 print:border-foreground" />
                                      </>
                                    ) : null}
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}
