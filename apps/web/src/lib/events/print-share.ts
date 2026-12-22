import { COMMUNITY_TIME_ZONE, formatDate, todayIso } from "./dates.ts";
import type {
  ParticipantSheetFestival,
  ParticipantSheetRow,
  PublicIntakeResponse,
} from "./sheet-api";

export type PrintLangMode = "en" | "hi" | "both";
export type PrintViewMode = "public" | "staff";

/**
 * The numbers of one person or a pair. A larger team would be a long row of numbers, so its players
 * have theirs beside their own names. Older copies on a phone do not have numbers.
 */
export function personNumbers(row: {
  members?: readonly { person_number?: string }[];
}): string {
  const members = row.members ?? [];
  if (members.length > 2) return "";
  return members
    .map((m) => m.person_number)
    .filter(Boolean)
    .join(", ");
}

export interface PublicPrintRow {
  registration_id: string;
  serial_no: number;
  player_name: string;
  player_name_hi: string;
  partner_team: string;
  partner_team_hi: string;
  village_unit: string;
  village_unit_hi: string;
  needs_partner: boolean;
  seed_number: number | null;
  entry_fee_amount: number;
  status: string;
  /** Spec 037: such as P-0427, one for each person of the entry. */
  person_numbers: string;
  public_intake_responses?: PublicIntakeResponse[];
}

export interface StaffPrintRow extends PublicPrintRow {
  father_or_spouse_name: string;
  phone: string;
}

export interface PrintCategoryGroup<TRow extends PublicPrintRow = PublicPrintRow> {
  category_id: string;
  category_name: string;
  category_name_hi: string;
  rows: TRow[];
}

export interface PrintActivityGroup<TRow extends PublicPrintRow = PublicPrintRow> {
  module_id: string;
  module_slug: string;
  activity_name: string;
  activity_name_hi: string;
  categories: PrintCategoryGroup<TRow>[];
  total_rows: number;
}

/**
 * Explicitly whitelist strictly public-safe fields for a single print row.
 * Never copies phone, email, DOB, age, father/spouse, district, notes,
 * staff_fields, or staff_members.
 */
export function toPublicPrintRow(
  row: ParticipantSheetRow,
  serialNo: number,
): PublicPrintRow {
  const rawPublicPrompts = row.public_intake_responses;

  return {
    registration_id: row.registration_id,
    serial_no: serialNo,
    player_name: row.player_name ?? "",
    player_name_hi: row.player_name_hi ?? "",
    partner_team: row.needs_partner ? "" : (row.partner_team ?? ""),
    partner_team_hi: row.needs_partner ? "" : (row.partner_team_hi ?? ""),
    village_unit: row.village_unit ?? "",
    village_unit_hi: row.village_unit_hi ?? "",
    needs_partner: Boolean(row.needs_partner),
    seed_number: row.seed_number ?? null,
    entry_fee_amount: Math.max(0, Math.trunc(row.entry_fee_amount ?? 0)),
    status: row.status,
    person_numbers: personNumbers(row),
    ...(Array.isArray(rawPublicPrompts) && rawPublicPrompts.length > 0
      ? {
          public_intake_responses: rawPublicPrompts.map((p) => ({
            key: String(p.key ?? ""),
            label: String(p.label ?? ""),
            label_hi: String(p.label_hi ?? ""),
            value: String(p.value ?? ""),
            value_label: String(p.value_label ?? ""),
            value_label_hi: String(p.value_label_hi ?? ""),
          })),
        }
      : {}),
  };
}

/**
 * Build a staff check-in row containing private verification details.
 * Must only be called when `is_staff_view === true`.
 */
export function toStaffPrintRow(
  row: ParticipantSheetRow,
  serialNo: number,
): StaffPrintRow {
  const base = toPublicPrintRow(row, serialNo);
  const sf = row.staff_fields;
  return {
    ...base,
    father_or_spouse_name: sf?.father_or_spouse_name ?? "",
    phone: sf?.phone ?? "",
  };
}

function buildGrouped<TRow extends PublicPrintRow>(
  rows: ParticipantSheetRow[],
  mapper: (row: ParticipantSheetRow, serialNo: number) => TRow,
  opts?: { moduleFilter?: string; categoryFilter?: string },
): PrintActivityGroup<TRow>[] {
  const moduleFilter = opts?.moduleFilter?.trim() || "";
  const categoryFilter = opts?.categoryFilter?.trim() || "";

  const filtered = rows.filter((row) => {
    if (
      row.status === "WITHDRAWN" ||
      row.status === "DISQUALIFIED"
    ) {
      return false;
    }
    if (
      moduleFilter &&
      row.module_id !== moduleFilter &&
      row.module_slug !== moduleFilter
    ) {
      return false;
    }
    if (categoryFilter && row.category_id !== categoryFilter) {
      return false;
    }
    return true;
  });

  const activityMap = new Map<
    string,
    {
      module_id: string;
      module_slug: string;
      activity_name: string;
      activity_name_hi: string;
      catMap: Map<string, PrintCategoryGroup<TRow>>;
    }
  >();

  for (const row of filtered) {
    let act = activityMap.get(row.module_id);
    if (!act) {
      act = {
        module_id: row.module_id,
        module_slug: row.module_slug,
        activity_name: row.activity_name,
        activity_name_hi: row.activity_name_hi ?? "",
        catMap: new Map(),
      };
      activityMap.set(row.module_id, act);
    }
    let cat = act.catMap.get(row.category_id);
    if (!cat) {
      cat = {
        category_id: row.category_id,
        category_name: row.category_name,
        category_name_hi: row.category_name_hi ?? "",
        rows: [],
      };
      act.catMap.set(row.category_id, cat);
    }
    cat.rows.push(mapper(row, cat.rows.length + 1));
  }

  return [...activityMap.values()].map((act) => {
    const categories = [...act.catMap.values()];
    const totalRows = categories.reduce((sum, c) => sum + c.rows.length, 0);
    return {
      module_id: act.module_id,
      module_slug: act.module_slug,
      activity_name: act.activity_name,
      activity_name_hi: act.activity_name_hi,
      categories,
      total_rows: totalRows,
    };
  });
}

export function groupRowsForPublicPrint(
  rows: ParticipantSheetRow[],
  opts?: { moduleFilter?: string; categoryFilter?: string },
): PrintActivityGroup<PublicPrintRow>[] {
  return buildGrouped(rows, toPublicPrintRow, opts);
}

export function groupRowsForStaffPrint(
  rows: ParticipantSheetRow[],
  opts?: { moduleFilter?: string; categoryFilter?: string },
): PrintActivityGroup<StaffPrintRow>[] {
  return buildGrouped(rows, toStaffPrintRow, opts);
}

export function formatBilingualLabel(
  en: string | null | undefined,
  hi: string | null | undefined,
  mode: PrintLangMode,
): string {
  const enTrim = (en ?? "").trim();
  const hiTrim = (hi ?? "").trim();
  if (mode === "hi") return hiTrim || enTrim;
  if (mode === "en") return enTrim || hiTrim;
  if (enTrim && hiTrim && enTrim !== hiTrim) return `${enTrim} / ${hiTrim}`;
  return enTrim || hiTrim;
}

/**
 * The time to check the list by, in both languages: when entries close, else the event's first day.
 * Null when that has passed, so an old notice never gives a past deadline.
 */
export function verificationDeadline(
  festival: { entries_close_at?: string | null; start_date?: string | null },
  now: Date = new Date(),
): { en: string; hi: string } | null {
  const closes = festival.entries_close_at ? new Date(festival.entries_close_at) : null;
  if (closes && !Number.isNaN(closes.getTime()) && closes > now) {
    const text = (tag: string) =>
      new Intl.DateTimeFormat(tag, {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "numeric",
        minute: "2-digit",
        timeZone: COMMUNITY_TIME_ZONE,
      }).format(closes);
    return { en: text("en-IN"), hi: text("hi-IN") };
  }
  const start = festival.start_date;
  if (start && start > todayIso(now)) {
    return { en: formatDate("en", start), hi: formatDate("hi", start) };
  }
  return null;
}

export function formatWhatsAppVerificationNotice(params: {
  festival: Pick<ParticipantSheetFestival, "title" | "title_hi" | "slug">;
  totalEntries: number;
  listUrl: string;
  registerUrl?: string;
  mode: PrintLangMode;
  deadlineLabel?: string;
  /** The same time written in Hindi; the English one is used when it is missing. */
  deadlineLabelHi?: string;
}): string {
  const { festival, totalEntries, listUrl, registerUrl, mode, deadlineLabel } =
    params;
  const deadlineHi = params.deadlineLabelHi || deadlineLabel;
  const titleEn = festival.title.trim();
  const titleHi = (festival.title_hi ?? "").trim() || titleEn;

  const enLines = [
    `*${titleEn}* — Participant Verification List`,
    `Total entries: ${totalEntries}`,
    deadlineLabel ? `Please verify before: ${deadlineLabel}` : "",
    "Please check your name, partner/team, category, and village/unit. If anything needs fixing, tap 'Suggest an Edit' on the list.",
    `Verify list: ${listUrl}`,
    registerUrl ? `Digitize / Add entry: ${registerUrl}` : "",
  ].filter(Boolean);

  const hiLines = [
    `*${titleHi}* — प्रतिभागी सत्यापन सूची`,
    `कुल प्रविष्टियाँ: ${totalEntries}`,
    deadlineHi ? `कृपया इस समय से पहले जाँच लें: ${deadlineHi}` : "",
    "कृपया अपना नाम, जोड़ीदार/टीम, श्रेणी और गाँव/इकाई जाँच लें। यदि कोई सुधार हो तो सूची में 'सुधार का सुझाव दें' दबाएँ।",
    `सूची देखें: ${listUrl}`,
    registerUrl ? `डिजिटलीकरण / नाम जोड़ें: ${registerUrl}` : "",
  ].filter(Boolean);

  if (mode === "en") return enLines.join("\n");
  if (mode === "hi") return hiLines.join("\n");
  return `${hiLines.join("\n")}\n\n---\n\n${enLines.join("\n")}`;
}

export function formatCircularShareText(params: {
  circularNumber?: string;
  title?: string;
  titleHi?: string;
  text?: string;
  textHi?: string;
  locale: string;
}): string {
  const isHi = params.locale === "hi";
  const number = (params.circularNumber ?? "").trim();
  const title = isHi
    ? (params.titleHi ?? "").trim() || (params.title ?? "").trim()
    : (params.title ?? "").trim() || (params.titleHi ?? "").trim();
  const body = isHi
    ? (params.textHi ?? "").trim() || (params.text ?? "").trim()
    : (params.text ?? "").trim() || (params.textHi ?? "").trim();

  const headerParts: string[] = [];
  if (number) headerParts.push(isHi ? `परिपत्र ${number}` : `Circular ${number}`);
  if (title) headerParts.push(title);

  const lines: string[] = [];
  if (headerParts.length > 0) lines.push(`*${headerParts.join(" — ")}*`);
  if (body) lines.push(body);
  return lines.join("\n\n");
}
