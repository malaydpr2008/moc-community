/**
 * Spec 023: Pure client helpers for pre-registration date validation,
 * eligibility guidance, and privacy-safe WhatsApp share messages.
 */

import { pick, pickField } from "../pick.ts";

export type IntakeEligibilityWarning =
  | "missing_dob"
  | "age_mismatch"
  | "missing_gender"
  | "gender_mismatch";

export function localTodayIso(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

export interface IntakeCategoryLike {
  age_min?: number | null;
  age_max?: number | null;
  age_group_filter?: string;
  gender_filter?: string;
}

const ISO_DATE_RX = /^(\d{4})-(\d{2})-(\d{2})$/;
const DMY_DATE_RX = /^(\d{1,2})[-/](\d{1,2})[-/](\d{4})$/;

/** Rejects impossible calendar dates (e.g. 31-09-2000) and future dates. */
export function validateDobInput(
  raw: string,
  todayIso?: string,
): { valid: boolean; iso: string | null; error?: "invalid_date" | "future_date" } {
  const text = raw.trim();
  if (!text) return { valid: true, iso: null };

  let year = 0;
  let month = 0;
  let day = 0;

  const isoMatch = ISO_DATE_RX.exec(text);
  const dmyMatch = DMY_DATE_RX.exec(text);
  if (isoMatch) {
    year = Number(isoMatch[1]);
    month = Number(isoMatch[2]);
    day = Number(isoMatch[3]);
  } else if (dmyMatch) {
    day = Number(dmyMatch[1]);
    month = Number(dmyMatch[2]);
    year = Number(dmyMatch[3]);
  } else {
    return { valid: false, iso: null, error: "invalid_date" };
  }

  if (year < 1900 || month < 1 || month > 12 || day < 1 || day > 31) {
    return { valid: false, iso: null, error: "invalid_date" };
  }

  const d = new Date(Date.UTC(year, month - 1, day));
  if (
    d.getUTCFullYear() !== year ||
    d.getUTCMonth() !== month - 1 ||
    d.getUTCDate() !== day
  ) {
    return { valid: false, iso: null, error: "invalid_date" };
  }

  const iso = `${String(year).padStart(4, "0")}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
  const today = todayIso ?? localTodayIso();
  if (iso > today) {
    return { valid: false, iso: null, error: "future_date" };
  }
  return { valid: true, iso };
}

export function computeAgeOn(
  dobIso: string | null | undefined,
  onDateIso?: string | null,
): number | null {
  if (!dobIso) return null;
  const parsed = validateDobInput(dobIso, "9999-12-31");
  if (!parsed.valid || !parsed.iso) return null;
  const ref = onDateIso && ISO_DATE_RX.test(onDateIso) ? onDateIso : localTodayIso();
  const [by, bm, bd] = parsed.iso.split("-").map(Number);
  const [ry, rm, rd] = ref.split("-").map(Number);
  let age = ry - by;
  if (rm < bm || (rm === bm && rd < bd)) age -= 1;
  return age >= 0 ? age : null;
}

function oldBand(age: number): string {
  if (age < 12) return "UNDER_12";
  if (age < 16) return "UNDER_16";
  if (age < 19) return "UNDER_19";
  if (age >= 45) return "SENIOR_45_PLUS";
  return "OPEN";
}

export function checkCategoryEligibility(opts: {
  age: number | null;
  gender: string;
  category: IntakeCategoryLike;
}): {
  eligible: boolean;
  hardMismatch: boolean;
  warnings: IntakeEligibilityWarning[];
} {
  const { age, gender, category } = opts;
  const warnings: IntakeEligibilityWarning[] = [];
  let hardMismatch = false;

  const hasAgeLimit =
    category.age_min != null ||
    category.age_max != null ||
    Boolean(category.age_group_filter);

  if (hasAgeLimit) {
    if (age == null) {
      warnings.push("missing_dob");
    } else if (category.age_min != null || category.age_max != null) {
      if (
        (category.age_min != null && age < category.age_min) ||
        (category.age_max != null && age > category.age_max)
      ) {
        warnings.push("age_mismatch");
        hardMismatch = true;
      }
    } else if (category.age_group_filter && oldBand(age) !== category.age_group_filter) {
      warnings.push("age_mismatch");
      hardMismatch = true;
    }
  }

  const reqGender = category.gender_filter || "";
  if (reqGender === "MALE" || reqGender === "FEMALE") {
    if (gender !== "MALE" && gender !== "FEMALE") {
      warnings.push("missing_gender");
    } else if (gender !== reqGender) {
      warnings.push("gender_mismatch");
      hardMismatch = true;
    }
  }

  return { eligible: warnings.length === 0, hardMismatch, warnings };
}

/** Strictly non-private WhatsApp receipt message (zero phone/DOB/father/district). */
export function buildReceiptShareText(opts: {
  eventTitle: string;
  referenceCode: string;
  status: string;
  fullName: string;
  villageUnit?: string;
  activities: string[];
  statusUrl: string;
  locale: string;
}): string {
  const hi = opts.locale === "hi";
  const who = opts.villageUnit ? `${opts.fullName} (${opts.villageUnit})` : opts.fullName;
  const statusText =
    opts.status === "AUTO_ADDED"
      ? hi
        ? "सूची में जोड़ दिया गया"
        : "Added to the event list"
      : hi
        ? "आयोजक की समीक्षा की प्रतीक्षा में"
        : "Waiting for organizer review";
  const list = opts.activities.length ? opts.activities.join(", ") : "—";
  if (hi) {
    return [
      `${opts.eventTitle} — डिजिटलीकरण रसीद`,
      `प्रविष्टि नंबर: ${opts.referenceCode}`,
      `नाम: ${who}`,
      `स्थिति: ${statusText}`,
      `गतिविधियाँ: ${list}`,
      `स्थिति देखें: ${opts.statusUrl}`,
    ].join("\n");
  }
  return [
    `${opts.eventTitle} — Digitization receipt`,
    `Entry number: ${opts.referenceCode}`,
    `Name: ${who}`,
    `Status: ${statusText}`,
    `Activities: ${list}`,
    `Check status: ${opts.statusUrl}`,
  ].join("\n");
}

/** Strictly non-private WhatsApp group verification message. */
export function buildVerificationShareText(opts: {
  eventTitle: string;
  approvedEntries: number;
  listUrl: string;
  registerUrl: string;
  /** What this website is (spec 036), just before the links. */
  platformLine?: string;
  locale: string;
  activities: Array<{ name: string; count: number }>;
}): string {
  const hi = opts.locale === "hi";
  const lines = opts.activities.map((a) => `• ${a.name}: ${a.count}`);
  if (hi) {
    return [
      `${opts.eventTitle} — सूची जाँच और डिजिटलीकरण`,
      `कुल प्रविष्टियाँ: ${opts.approvedEntries}`,
      ...lines,
      "",
      ...(opts.platformLine ? [opts.platformLine] : []),
      `सूची देखें: ${opts.listUrl}`,
      `नाम जोड़ें / सुधार करें: ${opts.registerUrl}`,
    ].join("\n");
  }
  return [
    `${opts.eventTitle} — Participant list & digitization`,
    `Total entries: ${opts.approvedEntries}`,
    ...lines,
    "",
    ...(opts.platformLine ? [opts.platformLine] : []),
    `View lists: ${opts.listUrl}`,
    `Digitize entry / Add event / Fix details: ${opts.registerUrl}`,
  ].join("\n");
}

/** Spec 024: Pure helpers for sport-vs-cultural classification and distinct-module cap counting. */
export interface CapModuleLike {
  id: string;
  kind?: string | null;
  template_type?: string | null;
  is_cultural?: boolean | null;
  categories: ReadonlyArray<{ id: string }>;
}

export interface CapLimitsLike {
  max_sports_per_person?: number | null;
  max_cultural_per_person?: number | null;
  /** Spec 033: games and cultural events together. */
  max_total_per_person?: number | null;
}

export interface CapCountsResult {
  sportsCount: number;
  culturalCount: number;
  sportsModuleIds: string[];
  culturalModuleIds: string[];
  sportsLimit: number | null;
  culturalLimit: number | null;
  sportsFull: boolean;
  culturalFull: boolean;
  sportsExceeded: boolean;
  culturalExceeded: boolean;
  totalCount: number;
  totalLimit: number | null;
  totalFull: boolean;
  totalExceeded: boolean;
}

export function isCulturalModule(mod: {
  kind?: string | null;
  template_type?: string | null;
  is_cultural?: boolean | null;
}): boolean {
  if (typeof mod.is_cultural === "boolean") {
    return mod.is_cultural;
  }
  const kind = (mod.kind ?? "").toUpperCase();
  if (kind === "FUN") return false;
  const template = (mod.template_type ?? "").toUpperCase();
  return (
    kind === "CULTURAL" ||
    kind === "OTHER" ||
    template === "JUDGE_RUBRIC" ||
    template === "PARTICIPATION"
  );
}

/**
 * Counts distinct modules per bucket (Q1: A — multiple categories inside the same
 * sport module count as 1 distinct sport; null limits mean unlimited).
 */
export function computeCapCounts(
  modules: ReadonlyArray<CapModuleLike>,
  selectedCategoryIds: Iterable<string>,
  limits?: CapLimitsLike | null,
): CapCountsResult {
  const selected = new Set(selectedCategoryIds);
  const sportsIds = new Set<string>();
  const culturalIds = new Set<string>();

  for (const mod of modules) {
    if (!mod.categories.some((cat) => selected.has(cat.id))) continue;
    // Fun games never count toward a limit (spec 032, FR-012).
    if ((mod.kind ?? "").toUpperCase() === "FUN") continue;
    if (isCulturalModule(mod)) {
      culturalIds.add(mod.id);
    } else {
      sportsIds.add(mod.id);
    }
  }

  const sportsLimit =
    limits?.max_sports_per_person === undefined ? null : limits.max_sports_per_person;
  const culturalLimit =
    limits?.max_cultural_per_person === undefined ? null : limits.max_cultural_per_person;
  const sportsCount = sportsIds.size;
  const culturalCount = culturalIds.size;
  const totalLimit = limits?.max_total_per_person ?? null;
  const totalCount = sportsCount + culturalCount;

  return {
    sportsCount,
    culturalCount,
    sportsModuleIds: [...sportsIds],
    culturalModuleIds: [...culturalIds],
    sportsLimit,
    culturalLimit,
    sportsFull: sportsLimit !== null && sportsCount >= sportsLimit,
    culturalFull: culturalLimit !== null && culturalCount >= culturalLimit,
    sportsExceeded: sportsLimit !== null && sportsCount > sportsLimit,
    culturalExceeded: culturalLimit !== null && culturalCount > culturalLimit,
    totalCount,
    totalLimit,
    totalFull: totalLimit !== null && totalCount >= totalLimit,
    totalExceeded: totalLimit !== null && totalCount > totalLimit,
  };
}

/** Spec 028: an activity's own question for people who enter. */
export interface IntakePromptLike {
  key: string;
  label?: string;
  label_hi?: string;
  kind?: string;
  required?: boolean;
  choices?: { value: string; label?: string; label_hi?: string }[];
}

export type IntakeAnswers = Record<string, string>;

/** The questions as the API stores them on an activity; anything else gives an empty list. */
export function asIntakePrompts(raw: unknown): IntakePromptLike[] {
  if (!Array.isArray(raw)) return [];
  return raw.filter(
    (item): item is IntakePromptLike =>
      Boolean(item) && typeof item === "object" && Boolean((item as IntakePromptLike).key),
  );
}

/** True when joining was refused only because the activity's questions or rules are unanswered. */
export function needsJoinForm(code: string | null | undefined): boolean {
  return code === "intake_prompt_required" || code === "rules_declaration_required";
}

/** What is still wrong with the answers (a message key of `intake`), or null when all is well. */
export function intakeExtrasProblem(
  prompts: IntakePromptLike[],
  answers: IntakeAnswers,
  rules: { required: boolean; accepted: boolean },
): "promptRequiredError" | "promptInvalidValueError" | "rulesDeclarationRequiredError" | null {
  for (const prompt of prompts) {
    const value = (answers[prompt.key] ?? "").trim();
    if (prompt.required && !value) return "promptRequiredError";
    if (value.length > 200) return "promptInvalidValueError";
    if (
      prompt.kind === "choice" &&
      value &&
      !(prompt.choices ?? []).some((choice) => choice.value === value)
    ) {
      return "promptInvalidValueError";
    }
  }
  return rules.required && !rules.accepted ? "rulesDeclarationRequiredError" : null;
}

/**
 * Answers as staff read them: the question and the chosen option in the reader's language. An
 * answer to a question that was removed since, or an unknown option, shows as it was stored.
 */
export function readableIntakeAnswers(
  locale: string,
  prompts: IntakePromptLike[],
  answers: Record<string, unknown> | null | undefined,
): { key: string; label: string; value: string }[] {
  const byKey = new Map(prompts.map((prompt) => [prompt.key, prompt]));
  return Object.entries(answers ?? {})
    .map(([key, raw]) => {
      const value = String(raw ?? "").trim();
      const prompt = byKey.get(key);
      const choice = prompt?.choices?.find((c) => c.value === value);
      return {
        key,
        label: pickField(locale, prompt, "label") || key,
        value: pickField(locale, choice, "label") || value,
      };
    })
    .filter((answer) => answer.value !== "");
}

/** One saved answer as people read it: the chosen option's name, else the answer as it was stored. */
export function answerValue(
  locale: string,
  answer: { value: string; value_label?: string; value_label_hi?: string },
): string {
  return pick(locale, answer.value_label, answer.value_label_hi) || answer.value;
}

/** True when a date and time is set and has passed. */
export function hasPassed(iso: string | null | undefined, now: number = Date.now()): boolean {
  if (!iso) return false;
  const at = new Date(iso).getTime();
  return !Number.isNaN(at) && at <= now;
}

/** Spec 028: when an activity closes: its own closing time, else the event's. */
export function closingTime(
  activity: { entries_close_at?: string | null } | null | undefined,
  festival: { entries_close_at?: string | null } | null | undefined,
): string | null {
  return activity?.entries_close_at || festival?.entries_close_at || null;
}
