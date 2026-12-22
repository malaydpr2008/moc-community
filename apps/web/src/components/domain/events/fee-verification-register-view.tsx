import { DocumentHeader } from "@/components/domain/events/document-header";
import { Calendar, MapPin, ShieldAlert } from "lucide-react";

import { COMMUNITY_TIME_ZONE, formatDateRange } from "@/lib/events/dates";
import {
  formatBilingualLabel,
  type PrintLangMode,
} from "@/lib/events/print-share";
import { cn } from "@/lib/utils";

export type FeeRegisterGroupBy = "player" | "village" | "activity";

export type FeeRegisterPaymentStatus =
  | "FREE"
  | "UNVERIFIED"
  | "PENDING"
  | "VERIFIED"
  | "REJECTED";

export interface FeeRegisterFestival {
  slug?: string;
  title: string;
  title_hi?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  venue?: string | null;
  venue_hi?: string | null;
}

export interface FeeRegisterSummary {
  total_participants: number;
  fully_paid_count: number;
  partial_or_unpaid_count: number;
  free_only_count: number;
}

export interface FeeRegisterGame {
  module_id: string;
  module_name: string;
  module_name_hi?: string | null;
  category_names: string[];
  entry_fee_amount: number;
  payment_status: FeeRegisterPaymentStatus;
  fee_due: number;
  receipt_code?: string | null;
}

/**
 * Staff-only participant row matching
 * GET /api/v1/festivals/<slug>/fee-verification-register/.
 */
export interface FeeRegisterRow {
  /** Empty for a player known only by name. */
  member_id: string;
  team_member_id?: string;
  display_name: string;
  display_name_hi?: string | null;
  father_or_spouse_name?: string | null;
  village_unit?: string | null;
  village_unit_hi?: string | null;
  phone?: string | null;
  games: FeeRegisterGame[];
  total_due: number;
  total_verified: number;
}

export interface FeeRegisterData {
  festival: FeeRegisterFestival;
  generated_at: string;
  summary: FeeRegisterSummary;
  rows: FeeRegisterRow[];
}

/**
 * All UI headings and labels must be supplied by the caller from
 * `en.json` / `hi.json` so translation parity stays centralized.
 */
export interface FeeRegisterLabels {
  title: string;
  generatedAt: string;
  staffNotice?: string;
  summaryTotalParticipants: string;
  summaryFullyPaid: string;
  summaryPartialOrUnpaid: string;
  summaryFreeOnly: string;
  unspecifiedVillage: string;
  participantsLabel: string;
  colSerial: string;
  colParticipant: string;
  colFatherSpouse: string;
  colVillage: string;
  colPhone: string;
  colGamesAndStatus: string;
  colCategories: string;
  colBalance: string;
  colEntryVerified: string;
  statusFree: string;
  statusVerified: string;
  statusPending: string;
  statusRejected: string;
  statusUnverified: string;
  dueLabel: string;
  verifiedLabel: string;
  allPaidLabel: string;
  emptyState: string;
}

export interface FeeVerificationRegisterViewProps {
  data: FeeRegisterData;
  groupBy: FeeRegisterGroupBy;
  langMode: PrintLangMode;
  labels: FeeRegisterLabels;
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

function formatTimestamp(iso: string | null | undefined, langMode: PrintLangMode): string {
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
  langMode: PrintLangMode;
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

interface RegisterSectionEntry {
  key: string;
  row: FeeRegisterRow;
  /** Non-null when grouped by activity so only that activity's game is rendered. */
  focusedGame: FeeRegisterGame | null;
}

interface RegisterSection {
  key: string;
  headingEn: string;
  headingHi: string;
  showHeading: boolean;
  entries: RegisterSectionEntry[];
}

function buildSections(
  rows: FeeRegisterRow[],
  groupBy: FeeRegisterGroupBy,
  unspecifiedVillage: string,
): RegisterSection[] {
  if (groupBy === "player") {
    return [
      {
        key: "all-players",
        headingEn: "",
        headingHi: "",
        showHeading: false,
        entries: rows.map((row) => ({
          key: `player-${row.member_id || row.team_member_id}`,
          row,
          focusedGame: null,
        })),
      },
    ];
  }

  if (groupBy === "village") {
    const map = new Map<string, RegisterSection>();
    for (const row of rows) {
      const en = (row.village_unit ?? "").trim();
      const hi = (row.village_unit_hi ?? "").trim();
      const key = (en || hi).toLocaleLowerCase() || "__unspecified__";
      let section = map.get(key);
      if (!section) {
        section = {
          key: `village-${key}`,
          headingEn: en || hi || unspecifiedVillage,
          headingHi: hi || en || unspecifiedVillage,
          showHeading: true,
          entries: [],
        };
        map.set(key, section);
      }
      section.entries.push({
        key: `village-${key}-${row.member_id || row.team_member_id}`,
        row,
        focusedGame: null,
      });
    }
    return [...map.values()];
  }

  // groupBy === "activity": include each participant under every game they registered for
  const map = new Map<string, RegisterSection>();
  for (const row of rows) {
    for (const game of row.games) {
      let section = map.get(game.module_id);
      if (!section) {
        section = {
          key: `activity-${game.module_id}`,
          headingEn: game.module_name,
          headingHi: (game.module_name_hi ?? "").trim(),
          showHeading: true,
          entries: [],
        };
        map.set(game.module_id, section);
      }
      section.entries.push({
        key: `activity-${game.module_id}-${row.member_id || row.team_member_id}`,
        row,
        focusedGame: game,
      });
    }
  }
  return [...map.values()]
    .map((section) => ({
      ...section,
      entries: [...section.entries].sort((a, b) =>
        a.row.display_name.localeCompare(b.row.display_name, "en", {
          sensitivity: "base",
        }),
      ),
    }))
    .sort((a, b) =>
      a.headingEn.localeCompare(b.headingEn, "en", { sensitivity: "base" }),
    );
}

function StatusBadge({
  status,
  labels,
}: {
  status: FeeRegisterPaymentStatus;
  labels: FeeRegisterLabels;
}) {
  const text =
    status === "FREE"
      ? labels.statusFree
      : status === "VERIFIED"
        ? labels.statusVerified
        : status === "PENDING"
          ? labels.statusPending
          : status === "REJECTED"
            ? labels.statusRejected
            : labels.statusUnverified;

  const tone =
    status === "VERIFIED"
      ? "border-emerald-700 bg-emerald-50 text-emerald-900 dark:border-emerald-500 dark:bg-emerald-950/60 dark:text-emerald-200 print:border-emerald-800 print:bg-emerald-50 print:text-emerald-950"
      : status === "FREE"
        ? "border-border bg-secondary/60 text-foreground print:border-stone-500 print:bg-stone-100 print:text-stone-900"
        : status === "PENDING"
          ? "border-amber-600 bg-amber-50 text-amber-950 dark:border-amber-500 dark:bg-amber-950/60 dark:text-amber-200 print:border-amber-700 print:bg-amber-50 print:text-amber-950"
          : "border-red-700 bg-red-50 text-red-900 dark:border-red-500 dark:bg-red-950/60 dark:text-red-200 print:border-red-800 print:bg-red-50 print:text-red-950";

  return (
    <span
      style={PRINT_EXACT_STYLE}
      className={cn(
        "inline-block rounded border px-1.5 py-0.5 text-base font-bold leading-tight print:text-xs",
        tone,
      )}
    >
      {text}
    </span>
  );
}

function GameItemLine({
  game,
  langMode,
  labels,
  showModuleName,
}: {
  game: FeeRegisterGame;
  langMode: PrintLangMode;
  labels: FeeRegisterLabels;
  showModuleName: boolean;
}) {
  const receiptCode =
    game.payment_status === "VERIFIED" ? (game.receipt_code ?? "").trim() : "";
  const feeDue = Math.max(0, Math.round(Number(game.fee_due ?? 0)));
  const categories = game.category_names.filter(Boolean).join(", ");

  return (
    <div className="space-y-0.5">
      <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1">
        {showModuleName ? (
          <span className="font-semibold text-foreground print:text-stone-950">
            <BilingualText
              en={game.module_name}
              hi={game.module_name_hi}
              langMode={langMode}
            />
          </span>
        ) : null}
        <StatusBadge status={game.payment_status} labels={labels} />
        {receiptCode ? (
          <span
            style={PRINT_EXACT_STYLE}
            className="rounded border border-emerald-700/50 bg-emerald-50/70 px-1.5 py-0.5 font-mono text-base font-bold tabular-nums text-emerald-950 dark:border-emerald-500/60 dark:bg-emerald-950/50 dark:text-emerald-200 print:border-stone-700 print:bg-white print:text-xs print:text-stone-950"
          >
            {receiptCode}
          </span>
        ) : null}
        {game.payment_status !== "FREE" &&
        game.payment_status !== "VERIFIED" &&
        feeDue > 0 ? (
          <span className="whitespace-nowrap font-semibold tabular-nums text-red-800 dark:text-red-300 print:text-red-900">
            {labels.dueLabel}: {formatInr(feeDue)}
          </span>
        ) : null}
      </div>
      {categories ? (
        <p className="break-words text-base text-muted-foreground print:text-xs print:text-stone-700">
          {categories}
        </p>
      ) : null}
    </div>
  );
}

function BalanceSummary({
  due,
  verified,
  labels,
}: {
  due: number;
  verified: number;
  labels: FeeRegisterLabels;
}) {
  const safeDue = Math.max(0, Math.round(Number(due ?? 0)));
  const safeVerified = Math.max(0, Math.round(Number(verified ?? 0)));

  return (
    <div className="space-y-0.5 text-base tabular-nums print:text-xs">
      <p className="whitespace-nowrap text-emerald-800 dark:text-emerald-300 print:text-stone-950">
        <span className="font-semibold">{labels.verifiedLabel}:</span>{" "}
        {formatInr(safeVerified)}
      </p>
      {safeDue > 0 ? (
        <p className="whitespace-nowrap font-bold text-red-800 dark:text-red-300 print:text-red-900">
          {labels.dueLabel}: {formatInr(safeDue)}
        </p>
      ) : (
        <p className="whitespace-nowrap text-muted-foreground print:text-stone-700">
          {labels.allPaidLabel}
        </p>
      )}
    </div>
  );
}

function PrintedCheckBox({ label }: { label: string }) {
  return (
    <span
      role="img"
      aria-label={label}
      className="mx-auto block h-6 w-6 rounded-[3px] border-2 border-stone-800 bg-white print:h-5 print:w-5"
    />
  );
}

export function FeeVerificationRegisterView({
  data,
  groupBy,
  langMode,
  labels,
  className,
}: FeeVerificationRegisterViewProps) {
  const sections = buildSections(data.rows, groupBy, labels.unspecifiedVillage);
  const { start_date: startDate, end_date: endDate } = data.festival;
  const dateRangeLabel = formatBilingualLabel(
    formatDateRange("en", startDate, endDate),
    formatDateRange("hi", startDate, endDate),
    langMode,
  );
  const venueLabel = formatBilingualLabel(
    data.festival.venue,
    data.festival.venue_hi,
    langMode,
  );
  const generatedAtLabel = formatTimestamp(data.generated_at, langMode);

  const summaryItems = [
    {
      key: "total",
      label: labels.summaryTotalParticipants,
      value: data.summary.total_participants,
      accent: "text-foreground print:text-stone-950",
    },
    {
      key: "paid",
      label: labels.summaryFullyPaid,
      value: data.summary.fully_paid_count,
      accent: "text-emerald-800 dark:text-emerald-300 print:text-emerald-950",
    },
    {
      key: "unpaid",
      label: labels.summaryPartialOrUnpaid,
      value: data.summary.partial_or_unpaid_count,
      accent: "text-red-800 dark:text-red-300 print:text-red-950",
    },
    {
      key: "free",
      label: labels.summaryFreeOnly,
      value: data.summary.free_only_count,
      accent: "text-muted-foreground print:text-stone-800",
    },
  ];

  const isActivityView = groupBy === "activity";

  return (
    <div
      style={PRINT_EXACT_STYLE}
      className={cn(
        "w-full max-w-full space-y-5 text-base text-foreground print:space-y-3 print:bg-white print:text-stone-950",
        className,
      )}
    >
      {/* Header */}
      <header className="space-y-2 border-b-2 border-foreground pb-3 print:border-stone-900 print:pb-2">
        <DocumentHeader slug={data.festival.slug} lang={langMode} />
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0 space-y-1">
            <p className="text-base font-semibold uppercase tracking-wide text-muted-foreground print:text-xs print:text-stone-700">
              {labels.title}
            </p>
            <h1 className="break-words text-2xl font-extrabold leading-tight print:text-xl print:text-stone-950">
              <BilingualText
                en={data.festival.title}
                hi={data.festival.title_hi}
                langMode={langMode}
              />
            </h1>
          </div>
          {labels.staffNotice ? (
            <span
              style={PRINT_EXACT_STYLE}
              className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500 bg-amber-50 px-3 py-1 text-base font-semibold text-amber-950 dark:border-amber-600 dark:bg-amber-950/60 dark:text-amber-200 print:border-stone-700 print:bg-stone-100 print:px-2 print:py-0.5 print:text-xs print:text-stone-950"
            >
              <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{labels.staffNotice}</span>
            </span>
          ) : null}
        </div>

        <div className="flex flex-wrap gap-x-4 gap-y-1 text-base text-muted-foreground print:text-sm print:text-stone-800">
          {dateRangeLabel ? (
            <span className="inline-flex items-center gap-1.5">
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
          {generatedAtLabel ? (
            <span className="tabular-nums">
              <span className="font-semibold text-foreground print:text-stone-950">
                {labels.generatedAt}:
              </span>{" "}
              {generatedAtLabel}
            </span>
          ) : null}
        </div>
      </header>

      {/* Summary Counts */}
      <section className="grid grid-cols-2 gap-3 sm:grid-cols-4 print:grid-cols-4 print:gap-2">
        {summaryItems.map((item) => (
          <div
            key={item.key}
            style={PRINT_EXACT_STYLE}
            className="rounded-xl border border-border bg-card p-3 print:rounded-none print:border-stone-700 print:bg-stone-50 print:p-2"
          >
            <p className="text-base leading-snug text-muted-foreground print:text-xs print:text-stone-700">
              {item.label}
            </p>
            <p
              className={cn(
                "mt-0.5 text-2xl font-extrabold tabular-nums print:text-lg",
                item.accent,
              )}
            >
              {item.value.toLocaleString("en-IN")}
            </p>
          </div>
        ))}
      </section>

      {/* Grouped Register Sections */}
      {sections.length === 0 || sections.every((s) => s.entries.length === 0) ? (
        <div className="rounded-2xl border border-dashed border-border bg-card p-8 text-center text-base text-muted-foreground print:rounded-none print:border-stone-600 print:bg-white print:text-stone-800">
          {labels.emptyState}
        </div>
      ) : (
        <div className="space-y-6 print:space-y-4">
          {sections.map((section, sectionIdx) => (
            <section
              key={section.key}
              className={cn(
                "space-y-3 print:space-y-2",
                sectionIdx > 0 && "print:break-before-page",
              )}
            >
              {section.showHeading ? (
                <div className="flex flex-wrap items-baseline justify-between gap-2 border-b-2 border-border pb-1.5 print:border-stone-800">
                  <h2 className="break-words text-xl font-bold text-foreground print:text-base print:text-stone-950">
                    <BilingualText
                      en={section.headingEn}
                      hi={section.headingHi}
                      langMode={langMode}
                    />
                  </h2>
                  <span className="text-base font-medium tabular-nums text-muted-foreground print:text-sm print:text-stone-800">
                    {labels.participantsLabel}: {section.entries.length}
                  </span>
                </div>
              ) : null}

              {/* Mobile card layout (<768px) — zero horizontal overflow at 360px */}
              <ul className="space-y-3 md:hidden print:hidden">
                {section.entries.map((entry, idx) => {
                  const { row, focusedGame } = entry;
                  const gamesToShow = focusedGame ? [focusedGame] : row.games;
                  const displayDue = focusedGame
                    ? focusedGame.payment_status === "FREE" ||
                      focusedGame.payment_status === "VERIFIED"
                      ? 0
                      : focusedGame.fee_due
                    : row.total_due;
                  const displayVerified = focusedGame
                    ? focusedGame.payment_status === "VERIFIED"
                      ? row.games.length === 1
                        ? row.total_verified
                        : Math.max(0, focusedGame.entry_fee_amount)
                      : 0
                    : row.total_verified;

                  return (
                    <li
                      key={entry.key}
                      className="space-y-2.5 rounded-2xl border border-border bg-card p-4 text-base"
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0 space-y-0.5">
                          <p className="break-words font-bold text-foreground">
                            <span className="mr-1.5 tabular-nums text-muted-foreground">
                              {idx + 1}.
                            </span>
                            <BilingualText
                              en={row.display_name}
                              hi={row.display_name_hi}
                              langMode={langMode}
                            />
                          </p>
                          {row.father_or_spouse_name ? (
                            <p className="break-words text-base text-muted-foreground">
                              <span className="font-semibold text-foreground">
                                {labels.colFatherSpouse}:
                              </span>{" "}
                              {row.father_or_spouse_name}
                            </p>
                          ) : null}
                          {row.village_unit || row.village_unit_hi ? (
                            <p className="break-words text-base text-muted-foreground">
                              <span className="font-semibold text-foreground">
                                {labels.colVillage}:
                              </span>{" "}
                              <BilingualText
                                en={row.village_unit}
                                hi={row.village_unit_hi}
                                langMode={langMode}
                              />
                            </p>
                          ) : null}
                          {row.phone ? (
                            <p className="break-all text-base tabular-nums text-muted-foreground">
                              <span className="font-semibold text-foreground">
                                {labels.colPhone}:
                              </span>{" "}
                              {row.phone}
                            </p>
                          ) : null}
                        </div>

                        <div className="flex shrink-0 flex-col items-center gap-1 pt-0.5">
                          <PrintedCheckBox label={labels.colEntryVerified} />
                          <span className="text-center text-base font-medium leading-tight text-muted-foreground">
                            {labels.colEntryVerified}
                          </span>
                        </div>
                      </div>

                      <div className="space-y-2 border-t border-border/70 pt-2">
                        {gamesToShow.map((game) => (
                          <GameItemLine
                            key={`${entry.key}-${game.module_id}`}
                            game={game}
                            langMode={langMode}
                            labels={labels}
                            showModuleName={!isActivityView}
                          />
                        ))}
                      </div>

                      <div className="border-t border-border/70 pt-2">
                        <BalanceSummary
                          due={displayDue}
                          verified={displayVerified}
                          labels={labels}
                        />
                      </div>
                    </li>
                  );
                })}
              </ul>

              {/* Tablet, Desktop & A4 Print table layout */}
              <div className="hidden overflow-hidden rounded-xl border border-border md:block print:block print:rounded-none print:border-stone-800">
                <table className="w-full table-fixed border-collapse text-left text-base print:text-xs">
                  <thead>
                    <tr
                      style={PRINT_EXACT_STYLE}
                      className="border-b border-border bg-secondary/60 text-foreground print:border-stone-800 print:bg-stone-100 print:text-stone-950"
                    >
                      <th className="w-[5%] border-r border-border px-2 py-2 text-center font-bold print:border-stone-500 print:px-1.5 print:py-1.5">
                        {labels.colSerial}
                      </th>
                      <th className="w-[17%] border-r border-border px-2 py-2 font-bold print:border-stone-500 print:px-1.5 print:py-1.5">
                        {labels.colParticipant}
                      </th>
                      <th className="w-[14%] border-r border-border px-2 py-2 font-bold print:border-stone-500 print:px-1.5 print:py-1.5">
                        {labels.colFatherSpouse}
                      </th>
                      <th className="w-[11%] border-r border-border px-2 py-2 font-bold print:border-stone-500 print:px-1.5 print:py-1.5">
                        {labels.colVillage}
                      </th>
                      <th className="w-[12%] border-r border-border px-2 py-2 font-bold print:border-stone-500 print:px-1.5 print:py-1.5">
                        {labels.colPhone}
                      </th>
                      <th className="w-[23%] border-r border-border px-2 py-2 font-bold print:border-stone-500 print:px-1.5 print:py-1.5">
                        {isActivityView
                          ? labels.colCategories
                          : labels.colGamesAndStatus}
                      </th>
                      <th className="w-[11%] border-r border-border px-2 py-2 font-bold print:border-stone-500 print:px-1.5 print:py-1.5">
                        {labels.colBalance}
                      </th>
                      <th className="w-[7%] px-2 py-2 text-center font-bold print:px-1 print:py-1.5">
                        {labels.colEntryVerified}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {section.entries.map((entry, idx) => {
                      const { row, focusedGame } = entry;
                      const gamesToShow = focusedGame ? [focusedGame] : row.games;
                      const displayDue = focusedGame
                        ? focusedGame.payment_status === "FREE" ||
                          focusedGame.payment_status === "VERIFIED"
                          ? 0
                          : focusedGame.fee_due
                        : row.total_due;
                      const displayVerified = focusedGame
                        ? focusedGame.payment_status === "VERIFIED"
                          ? row.games.length === 1
                            ? row.total_verified
                            : Math.max(0, focusedGame.entry_fee_amount)
                          : 0
                        : row.total_verified;

                      return (
                        <tr
                          key={entry.key}
                          className="break-inside-avoid border-b border-border last:border-b-0 print:break-inside-avoid print:border-stone-500"
                        >
                          <td className="border-r border-border px-2 py-2 text-center align-top tabular-nums print:border-stone-500 print:px-1.5 print:py-1.5">
                            {idx + 1}
                          </td>
                          <td className="break-words border-r border-border px-2 py-2 align-top font-semibold print:border-stone-500 print:px-1.5 print:py-1.5">
                            <BilingualText
                              en={row.display_name}
                              hi={row.display_name_hi}
                              langMode={langMode}
                              stacked={langMode === "both"}
                            />
                          </td>
                          <td className="break-words border-r border-border px-2 py-2 align-top print:border-stone-500 print:px-1.5 print:py-1.5">
                            {(row.father_or_spouse_name ?? "").trim() || "—"}
                          </td>
                          <td className="break-words border-r border-border px-2 py-2 align-top print:border-stone-500 print:px-1.5 print:py-1.5">
                            <BilingualText
                              en={row.village_unit}
                              hi={row.village_unit_hi}
                              langMode={langMode}
                              stacked={langMode === "both"}
                            />
                          </td>
                          <td className="break-all border-r border-border px-2 py-2 align-top tabular-nums print:border-stone-500 print:px-1.5 print:py-1.5">
                            {(row.phone ?? "").trim() || "—"}
                          </td>
                          <td className="space-y-1.5 border-r border-border px-2 py-2 align-top print:border-stone-500 print:px-1.5 print:py-1.5">
                            {gamesToShow.map((game) => (
                              <GameItemLine
                                key={`${entry.key}-${game.module_id}`}
                                game={game}
                                langMode={langMode}
                                labels={labels}
                                showModuleName={!isActivityView}
                              />
                            ))}
                          </td>
                          <td className="border-r border-border px-2 py-2 align-top print:border-stone-500 print:px-1.5 print:py-1.5">
                            <BalanceSummary
                              due={displayDue}
                              verified={displayVerified}
                              labels={labels}
                            />
                          </td>
                          <td className="px-2 py-2 text-center align-middle print:px-1 print:py-1.5">
                            <PrintedCheckBox label={labels.colEntryVerified} />
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
