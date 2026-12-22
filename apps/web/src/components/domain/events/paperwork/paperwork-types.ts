/**
 * Shared types and pure bilingual helpers for Spec 030 printable A4 paperwork sheets.
 *
 * Intentionally has zero runtime `@/` imports and does not depend on `next-intl`
 * so staff on an English UI can print pure Hindi (`"hi"`) or bilingual (`"both"`)
 * sheets cleanly (and vice versa).
 *
 * Privacy invariant: none of these interfaces carry private personal fields
 * (phone, email, address, date_of_birth, approx_age, father_or_spouse_name,
 * verification notes, staff notes, or payment receipt data).
 */

export type PaperworkLang = "en" | "hi" | "both";

export type PaperworkDocType =
  | "all"
  | "brackets"
  | "scorecards"
  | "rubrics"
  | "heats"
  | "stage_queue"
  | "innings";

export type PaperworkScope = "FULL_FESTIVAL" | "ASSIGNED_ACTIVITIES";

export interface PaperworkFestivalInfo {
  id: string;
  slug: string;
  title: string;
  title_hi?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  venue?: string | null;
  venue_hi?: string | null;
}

export interface PaperworkParticipant {
  serial_no: number;
  registration_id: string;
  /** Spec 037: empty for a team. */
  person_number?: string;
  display_name: string;
  display_name_hi?: string | null;
  village_unit?: string | null;
  village_unit_hi?: string | null;
  seed_number?: number | null;
  team_member_names?: string[];
  /** Spec 031: the squad for team sheets (names, village and team role only). */
  team_players?: PaperworkTeamPlayer[];
  performance_title?: string | null;
}

export interface PaperworkTeamPlayer {
  person_number?: string;
  name: string;
  name_hi?: string | null;
  village?: string | null;
  village_hi?: string | null;
  role_label?: string | null;
  is_captain?: boolean;
}

export interface PaperworkMatch {
  match_number: number;
  round_number: number;
  round_label?: string | null;
  round_label_hi?: string | null;
  stage?: string | null;
  group_label?: string | null;
  bracket_position?: number | null;
  court_or_table?: string | null;
  scheduled_at?: string | null;
  side_a_name?: string | null;
  side_a_name_hi?: string | null;
  side_a_village?: string | null;
  side_a_village_hi?: string | null;
  side_a_seed?: number | null;
  side_b_name?: string | null;
  side_b_name_hi?: string | null;
  side_b_village?: string | null;
  side_b_village_hi?: string | null;
  side_b_seed?: number | null;
  is_bye?: boolean;
  status?: string | null;
  side_a_registration_id?: string | null;
  side_b_registration_id?: string | null;
  /** Innings games: overs per side for this match (reduced overs, else the game's). */
  overs?: number | null;
}

export interface PaperworkHeat {
  id?: string;
  round_number: number;
  heat_number: number;
  label?: string | null;
  is_final?: boolean;
  status?: string | null;
  participant_registration_ids?: string[];
  qualifier_registration_ids?: string[];
}

export interface PaperworkPodiumEntry {
  rank: number;
  registration_id?: string | null;
  display_name: string;
  display_name_hi?: string | null;
  village_unit?: string | null;
  village_unit_hi?: string | null;
  result_note?: string | null;
}

export interface PaperworkPerformance {
  id?: string;
  order_number: number;
  registration_id?: string | null;
  display_name: string;
  display_name_hi?: string | null;
  village_unit?: string | null;
  village_unit_hi?: string | null;
  team_member_names?: string[];
  performance_title?: string | null;
  title_or_topic?: string | null;
  genre?: string | null;
  status?: string | null;
}

export interface PaperworkCategory {
  id: string;
  name: string;
  name_hi?: string | null;
  entry_type: string;
  format: string;
  draw_state?: string | null;
  calling_queue_locked?: boolean;
  calling_session_starts_at?: string | null;
  /** Staff-only planning duration shown strictly on printed Anchor Cue Sheets. */
  calling_slot_duration_minutes?: number | null;
  calling_stage_label?: string | null;
  calling_stage_label_hi?: string | null;
  playing?: number | null;
  squad_max?: number | null;
  participants: PaperworkParticipant[];
  matches: PaperworkMatch[];
  heats: PaperworkHeat[];
  podium: PaperworkPodiumEntry[];
  performances: PaperworkPerformance[];
}

export interface PaperworkModule {
  id: string;
  slug: string;
  name: string;
  name_hi?: string | null;
  kind: string;
  template_type: string;
  template_config: Record<string, unknown>;
  categories: PaperworkCategory[];
}

export interface PaperworkPackData {
  festival: PaperworkFestivalInfo;
  generated_at: string;
  scope: PaperworkScope;
  doc_type: PaperworkDocType;
  blank_count: number;
  judge_copies: number;
  modules: PaperworkModule[];
}

export interface PaperworkRubricCriterion {
  key: string;
  label: string;
  label_hi?: string;
  max_score: number;
  weight?: number;
}

export const PAPERWORK_PRINT_EXACT_STYLE = {
  printColorAdjust: "exact" as const,
  WebkitPrintColorAdjust: "exact" as const,
};

const DEFAULT_TIME_ZONE = "Asia/Kolkata";

/**
 * Pick a bilingual string strictly from `lang` (`"en" | "hi" | "both"`),
 * falling back to the other language only when the requested one is empty.
 */
export function paperworkText(
  lang: PaperworkLang,
  en: string | null | undefined,
  hi: string | null | undefined,
  separator = " / ",
): string {
  const enTrim = (en ?? "").trim();
  const hiTrim = (hi ?? "").trim();
  if (!enTrim && !hiTrim) return "";
  if (lang === "hi") return hiTrim || enTrim;
  if (lang === "en") return enTrim || hiTrim;
  if (enTrim && hiTrim && enTrim !== hiTrim) {
    return `${enTrim}${separator}${hiTrim}`;
  }
  return enTrim || hiTrim;
}

/**
 * Format an ISO calendar date (`YYYY-MM-DD`) in EN, HI, or EN / HI.
 */
export function formatPaperworkDate(
  lang: PaperworkLang,
  iso: string | null | undefined,
  withYear = true,
): string {
  if (!iso) return "";
  const parts = iso.slice(0, 10).split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => !Number.isFinite(n))) return iso;
  const date = new Date(Date.UTC(parts[0]!, (parts[1]! || 1) - 1, parts[2]! || 1));
  const fmt = (tag: string) =>
    new Intl.DateTimeFormat(tag, {
      day: "numeric",
      month: "short",
      ...(withYear ? { year: "numeric" } : {}),
      timeZone: "UTC",
    }).format(date);

  if (lang === "hi") return fmt("hi-IN");
  if (lang === "en") return fmt("en-IN");
  return `${fmt("en-IN")} / ${fmt("hi-IN")}`;
}

/**
 * Format a festival start/end date range in EN, HI, or EN / HI.
 */
export function formatPaperworkDateRange(
  lang: PaperworkLang,
  start: string | null | undefined,
  end: string | null | undefined,
): string {
  if (!start) return "";
  if (!end || end === start) return formatPaperworkDate(lang, start);
  const sameYear = start.slice(0, 4) === end.slice(0, 4);
  const fmtPair = (target: "en" | "hi") =>
    `${formatPaperworkDate(target, start, !sameYear)} – ${formatPaperworkDate(target, end, true)}`;
  if (lang === "hi") return fmtPair("hi");
  if (lang === "en") return fmtPair("en");
  return `${fmtPair("en")} / ${fmtPair("hi")}`;
}

/**
 * Format a UTC/offset ISO datetime in the community time zone for print headers.
 */
export function formatPaperworkDateTime(
  lang: PaperworkLang,
  iso: string | null | undefined,
  timeZone = DEFAULT_TIME_ZONE,
): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const fmt = (tag: string) =>
    new Intl.DateTimeFormat(tag, {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone,
    }).format(date);

  if (lang === "hi") return fmt("hi-IN");
  if (lang === "en") return fmt("en-IN");
  return `${fmt("en-IN")} / ${fmt("hi-IN")}`;
}

/**
 * Format a bilingual UI label using inline EN / HI strings (used only inside
 * standalone A4 print sheets that must render independently of `next-intl`).
 */
export function pl(lang: PaperworkLang, en: string, hi: string): string {
  return paperworkText(lang, en, hi);
}

/**
 * Safely parse rubric criteria from `module.template_config.criteria`.
 */
export function extractRubricCriteria(
  templateConfig: Record<string, unknown> | null | undefined,
): PaperworkRubricCriterion[] {
  const raw = templateConfig?.criteria;
  if (Array.isArray(raw) && raw.length > 0) {
    const parsed: PaperworkRubricCriterion[] = [];
    raw.forEach((item, index) => {
      if (!item || typeof item !== "object") return;
      const obj = item as Record<string, unknown>;
      const label = String(obj.label ?? obj.name ?? `Criterion ${index + 1}`).trim();
      const labelHi =
        typeof obj.label_hi === "string"
          ? obj.label_hi.trim()
          : typeof obj.name_hi === "string"
            ? obj.name_hi.trim()
            : undefined;
      const maxNum = Number(obj.max_score ?? obj.max ?? 10);
      const weightNum = Number(obj.weight ?? 1);
      parsed.push({
        key: String(obj.key ?? `c_${index + 1}`),
        label: label || `Criterion ${index + 1}`,
        ...(labelHi ? { label_hi: labelHi } : {}),
        max_score: Number.isFinite(maxNum) && maxNum > 0 ? maxNum : 10,
        weight: Number.isFinite(weightNum) && weightNum > 0 ? weightNum : 1,
      });
    });
    if (parsed.length > 0) return parsed;
  }
  return [
    {
      key: "overall",
      label: "Overall Score",
      label_hi: "कुल अंक",
      max_score: 10,
      weight: 1,
    },
  ];
}

/**
 * Template-derived scorecard heading with zero starter activity names.
 */
export function templateScorecardTitle(
  templateType: string,
  lang: PaperworkLang,
): string {
  switch (templateType) {
    case "SETS_POINTS":
      return pl(lang, "Sets & Points Scorecard", "सेट एवं अंक स्कोरकार्ड");
    case "WIN_DRAW_LOSS":
      return pl(lang, "Win / Draw / Loss Scorecard", "जीत / बराबरी / हार स्कोरकार्ड");
    case "CRICKET_INNINGS":
      return pl(lang, "Innings Scorecard", "पारी स्कोरकार्ड");
    default:
      return pl(lang, "Match Scorecard", "मैच स्कोरकार्ड");
  }
}

/**
 * Friendly bilingual label for a category format enum value.
 */
export function categoryFormatLabel(format: string, lang: PaperworkLang): string {
  switch (format) {
    case "KNOCKOUT":
      return pl(lang, "Knockout", "नॉकआउट");
    case "ROUND_ROBIN":
      return pl(lang, "Round Robin", "राउंड रॉबिन");
    case "GROUPS_KNOCKOUT":
      return pl(lang, "Groups + Knockout", "ग्रुप + नॉकआउट");
    case "DIRECT_PODIUM":
      return pl(lang, "Direct Podium / Heats", "सीधा पोडियम / हीट्स");
    default:
      return pl(lang, "Manual / Open", "मैनुअल / ओपन");
  }
}

export interface PaperworkSearchableParticipant {
  display_name: string;
  display_name_hi?: string | null;
  village_unit?: string | null;
  village_unit_hi?: string | null;
  serial_no?: number;
}

/**
 * Pure bilingual participant matcher shared by Spec 030 pickers (EN/HI name,
 * village/unit EN/HI, or serial #).
 */
export function matchesBilingualParticipantSearch(
  entry: PaperworkSearchableParticipant,
  rawQuery: string,
): boolean {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return true;
  const hay = [
    entry.display_name,
    entry.display_name_hi ?? "",
    entry.village_unit ?? "",
    entry.village_unit_hi ?? "",
    entry.serial_no !== undefined ? `#${entry.serial_no} ${entry.serial_no}` : "",
  ]
    .join(" ")
    .toLowerCase();
  return hay.includes(q);
}

export interface PodiumDraftValidationInput {
  rank: number;
  registration_id: string;
  result_note?: string | null;
}

export type PodiumValidationResult =
  | { ok: true; places: Array<{ rank: 1 | 2 | 3; registration_id: string; result_note: string }> }
  | {
      ok: false;
      code:
        | "empty"
        | "invalid_rank"
        | "duplicate"
        | "max_per_rank"
        | "max_total"
        | "note_too_long";
    };

export const MAX_PODIUM_PER_RANK = 4;
export const MAX_PODIUM_TOTAL = 12;
export const MAX_RESULT_NOTE_LENGTH = 120;

/**
 * Validate Direct Podium entries: min 1 / max 12 total, ranks 1..3 (optional 2nd/3rd),
 * up to 4 tied winners per rank, zero duplicate registrations, and result_note <= 120 chars.
 */
export function validatePodiumPlaces(
  rawPlaces: ReadonlyArray<PodiumDraftValidationInput>,
): PodiumValidationResult {
  const active = rawPlaces.filter((p) => Boolean((p.registration_id ?? "").trim()));
  if (active.length === 0) return { ok: false, code: "empty" };
  if (active.length > MAX_PODIUM_TOTAL) return { ok: false, code: "max_total" };

  const seen = new Set<string>();
  const rankCounts: Record<1 | 2 | 3, number> = { 1: 0, 2: 0, 3: 0 };
  const normalized: Array<{ rank: 1 | 2 | 3; registration_id: string; result_note: string }> = [];

  for (const item of active) {
    if (item.rank !== 1 && item.rank !== 2 && item.rank !== 3) {
      return { ok: false, code: "invalid_rank" };
    }
    const id = item.registration_id.trim();
    if (seen.has(id)) return { ok: false, code: "duplicate" };
    seen.add(id);

    rankCounts[item.rank] += 1;
    if (rankCounts[item.rank] > MAX_PODIUM_PER_RANK) {
      return { ok: false, code: "max_per_rank" };
    }

    const note = (item.result_note ?? "").trim();
    if (note.length > MAX_RESULT_NOTE_LENGTH) {
      return { ok: false, code: "note_too_long" };
    }

    normalized.push({ rank: item.rank, registration_id: id, result_note: note });
  }

  return { ok: true, places: normalized };
}

/** Clamp per-module blank scorecard count to the contract bounds (0..50). */
export function clampBlankCount(raw: number): number {
  if (!Number.isFinite(raw)) return 0;
  return Math.min(50, Math.max(0, Math.floor(raw)));
}

/** Clamp Judge Rubric copy count to the contract bounds (1..10). */
export function clampJudgeCopies(raw: number): number {
  if (!Number.isFinite(raw)) return 1;
  return Math.min(10, Math.max(1, Math.floor(raw)));
}

/** Build ordered Judge 1..N pagination descriptors for print sheets. */
export function buildJudgeCopyPages(rawCopies: number): Array<{
  judgeNumber: number;
  totalCopies: number;
}> {
  const totalCopies = clampJudgeCopies(rawCopies);
  return Array.from({ length: totalCopies }, (_, i) => ({
    judgeNumber: i + 1,
    totalCopies,
  }));
}

/** Deduplicate UUID/ID string arrays preserving first-seen order (used by outbox/heats). */
export function normalizeUniqueIds(ids: ReadonlyArray<string>): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of ids) {
    const id = String(raw ?? "").trim();
    if (!id || seen.has(id)) continue;
    seen.add(id);
    out.push(id);
  }
  return out;
}
