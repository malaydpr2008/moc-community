/**
 * Spec 032: the public sign-up form without its screen: fees before sending, required details,
 * team player names, and the answers kept on the phone until they are sent.
 */

import { checkCategoryEligibility, type IntakeCategoryLike } from "./intake.ts";

/** Spec 038: whom this registration is for. Empty until the person has answered. */
export type SignupWho = "" | "SELF" | "OTHER" | "GUEST";

export type PartnerMode = "NONE" | "NAMED" | "LOOKING";
export type TeamMode = "NONE" | "HAVE_TEAM" | "FIND_TEAM";

export interface SignupChoice {
  partner_mode: PartnerMode;
  partner_name: string;
  partner_phone: string;
  performance_title: string;
  team_mode: TeamMode;
  team_name: string;
  /** One name on each line, as typed. */
  team_players: string;
}

export const MAX_TEAM_PLAYERS = 30;

export function isTeamType(entryType: string): boolean {
  return entryType === "TEAM" || entryType === "GROUP";
}

export function newChoice(entryType: string): SignupChoice {
  return {
    partner_mode: entryType === "DOUBLES" ? "LOOKING" : "NONE",
    partner_name: "",
    partner_phone: "",
    performance_title: "",
    team_mode: isTeamType(entryType) ? "FIND_TEAM" : "NONE",
    team_name: "",
    team_players: "",
  };
}

const nameKey = (name: string) => name.trim().replace(/\s+/g, " ").toLowerCase();

/** The other players of a team: one per line or comma, without repeats and without the captain. */
export function teamPlayerNames(text: string, ownName = ""): string[] {
  const seen = new Set([nameKey(ownName)]);
  const out: string[] = [];
  for (const raw of text.split(/[\n,;]+/)) {
    // People paste numbered lists: "1. Name", "2) Name".
    const name = raw.trim().replace(/^\d+\s*[.)-]\s*/, "").replace(/\s+/g, " ");
    const key = nameKey(name);
    if (!key || seen.has(key)) continue;
    seen.add(key);
    out.push(name);
  }
  return out;
}

export interface FeeModuleLike {
  id: string;
  entry_fee_amount?: number | null;
  effective_fee_billing_basis?: string | null;
  categories: ReadonlyArray<{ id: string }>;
}

export interface SignupFeeLine {
  moduleId: string;
  categoryIds: string[];
  /** What the person signing up owes for this game. */
  amount: number;
  noFee: boolean;
  /** The whole pair or team, when its players are named on the form. */
  team: { players: number; total: number } | null;
}

export interface SignupFees {
  lines: SignupFeeLine[];
  total: number;
}

/** The fee is per player and per game: several groups of one game are one fee. */
export function signupFees(
  modules: ReadonlyArray<FeeModuleLike>,
  selected: Readonly<Record<string, SignupChoice>>,
  ownName = "",
  /** Spec 035: the signed-in person owes no fee in this event; their teammates still do. */
  noFee = false,
): SignupFees {
  const lines: SignupFeeLine[] = [];
  for (const mod of modules) {
    const chosen = mod.categories.filter((c) => c.id in selected);
    if (chosen.length === 0) continue;
    const fee = Math.max(0, Math.trunc(Number(mod.entry_fee_amount ?? 0)) || 0);
    const basis = mod.effective_fee_billing_basis ?? "PER_ACTIVITY";
    let others = 0;
    for (const cat of chosen) {
      const choice = selected[cat.id];
      if (choice.team_mode === "HAVE_TEAM") {
        others = Math.max(others, teamPlayerNames(choice.team_players, ownName).length);
      } else if (choice.partner_mode === "NAMED" && choice.partner_name.trim()) {
        others = Math.max(others, 1);
      }
    }
    lines.push({
      moduleId: mod.id,
      categoryIds: chosen.map((c) => c.id),
      amount: noFee ? 0 : basis === "PER_ENTRY" ? fee * chosen.length : fee,
      noFee: noFee && fee > 0,
      team:
        others > 0 && fee > 0
          ? { players: others + 1, total: basis === "PER_TEAM" ? fee : fee * (others + (noFee ? 0 : 1)) }
          : null,
    });
  }
  return { lines, total: lines.reduce((sum, line) => sum + line.amount, 0) };
}

export type RequiredDetail =
  | "father_or_spouse_name"
  | "village_unit"
  | "phone"
  | "age"
  | "gender";

export interface DetailsLike {
  fatherName: string;
  villageUnit: string;
  phone: string;
  submittedByPhone: string;
  age: number | null;
  gender: string;
}

/** FR-022: the same rule as the API, so people see what is missing before they send. */
export function missingDetails(
  details: DetailsLike,
  groups: ReadonlyArray<{
    age_min?: number | null;
    age_max?: number | null;
    age_group_filter?: string;
    gender_filter?: string;
  }>,
): RequiredDetail[] {
  const missing: RequiredDetail[] = [];
  if (!details.fatherName.trim()) missing.push("father_or_spouse_name");
  if (!details.villageUnit.trim()) missing.push("village_unit");
  if (!details.phone.trim() && !details.submittedByPhone.trim()) missing.push("phone");
  const needsAge = groups.some(
    (g) => g.age_min != null || g.age_max != null || Boolean(g.age_group_filter),
  );
  if (needsAge && details.age == null) missing.push("age");
  const needsGender = groups.some(
    (g) => g.gender_filter === "MALE" || g.gender_filter === "FEMALE",
  );
  if (needsGender && details.gender !== "MALE" && details.gender !== "FEMALE") {
    missing.push("gender");
  }
  return missing;
}

/** Why a group cannot be chosen by this person. */
export type NoFit = "age" | "gender" | "ask" | "closed" | "entered";

export interface PlayerLike {
  age: number | null;
  gender: string;
}

export function noFit(
  category: IntakeCategoryLike & { id: string },
  player: PlayerLike,
  entered: ReadonlySet<string> = new Set(),
  gameClosed = false,
): NoFit | null {
  if (entered.has(category.id)) return "entered";
  if (gameClosed) return "closed";
  const fit = checkCategoryEligibility({ ...player, category });
  if (fit.warnings.includes("gender_mismatch")) return "gender";
  if (fit.hardMismatch) return "age";
  // Neither man nor woman, and the group is for one of them: the organizer decides, not a form.
  if (player.gender && fit.warnings.includes("missing_gender")) return "ask";
  return null;
}

/** Games with the groups that fit the person; everything else goes behind one link, with its reason. */
export function fittingGames<
  C extends IntakeCategoryLike & { id: string },
  M extends { categories: readonly C[]; intake_state?: string | null },
>(
  modules: readonly M[],
  player: PlayerLike,
  entered: ReadonlySet<string> = new Set(),
): { games: { mod: M; groups: C[] }[]; others: { mod: M; group: C; reason: NoFit }[] } {
  const games: { mod: M; groups: C[] }[] = [];
  const others: { mod: M; group: C; reason: NoFit }[] = [];
  for (const mod of modules) {
    const closed = mod.intake_state === "CLOSED" || mod.intake_state === "NOT_YET";
    const groups: C[] = [];
    for (const group of mod.categories) {
      const reason = noFit(group, player, entered, closed);
      if (reason) others.push({ mod, group, reason });
      else groups.push(group);
    }
    if (groups.length > 0) games.push({ mod, groups });
  }
  return { games, others };
}

/** The one fee of all games that cost something, or null when they differ: then each row says its own. */
export function commonFee(modules: readonly { entry_fee_amount?: number | null }[]): number | null {
  const fees = new Set(modules.map((m) => Number(m.entry_fee_amount ?? 0)).filter((f) => f > 0));
  return fees.size === 1 ? ([...fees][0] ?? null) : null;
}

/** What the first step asks somebody the site knows: only what the card lacks. */
export function askedDetails(
  missing: readonly string[],
  groups: Parameters<typeof missingDetails>[1],
): string[] {
  const needed = new Set<string>(
    missingDetails(
      { fatherName: "x", villageUnit: "x", phone: "x", submittedByPhone: "", age: null, gender: "" },
      groups,
    ),
  );
  return missing.filter((f) => (f !== "age" && f !== "gender") || needed.has(f));
}

/** The answers on the form, kept on this phone until they are sent or cleared (FR-026). */
export interface SignupDraft {
  savedAt: number;
  /** One key per attempt, so sending again after a lost reply can never make a second sign-up. */
  key: string;
  form: Record<string, string>;
  onBehalf: boolean;
  who: SignupWho;
  /** A child linked to the account, when the registration is for them. */
  childId: string;
  selected: Record<string, SignupChoice>;
  answers: Record<string, Record<string, string>>;
  rules: Record<string, boolean>;
}

const DRAFT_DAYS = 14;
const WHO: readonly SignupWho[] = ["SELF", "OTHER", "GUEST"];

export function draftKey(slug: string): string {
  return `moc_signup_draft:${slug}`;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  Boolean(value) && typeof value === "object" && !Array.isArray(value);

function textMap(raw: unknown): Record<string, string> {
  if (!isRecord(raw)) return {};
  return Object.fromEntries(
    Object.entries(raw).filter((e): e is [string, string] => typeof e[1] === "string"),
  );
}

/** Reads a saved draft; anything old or damaged counts as none. */
export function parseDraft(raw: string | null, now: number = Date.now()): SignupDraft | null {
  if (!raw) return null;
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(data) || typeof data.key !== "string" || typeof data.savedAt !== "number") {
    return null;
  }
  if (now - data.savedAt > DRAFT_DAYS * 86_400_000) return null;
  const selected: Record<string, SignupChoice> = {};
  if (isRecord(data.selected)) {
    for (const [id, choice] of Object.entries(data.selected)) {
      if (isRecord(choice)) selected[id] = { ...newChoice(""), ...choice } as SignupChoice;
    }
  }
  const answers: Record<string, Record<string, string>> = {};
  if (isRecord(data.answers)) {
    for (const [id, value] of Object.entries(data.answers)) answers[id] = textMap(value);
  }
  const rules: Record<string, boolean> = {};
  if (isRecord(data.rules)) {
    for (const [id, value] of Object.entries(data.rules)) rules[id] = value === true;
  }
  return {
    savedAt: data.savedAt,
    key: data.key,
    form: textMap(data.form),
    onBehalf: data.onBehalf === true,
    // Drafts from before spec 038 only knew "for me".
    who: WHO.find((w) => w === data.who) ?? (data.forSelf === true ? "SELF" : ""),
    childId: typeof data.childId === "string" ? data.childId : "",
    selected,
    answers,
    rules,
  };
}

/** True when there is something worth keeping: an empty form leaves nothing on the phone. */
export function draftHasAnswers(draft: Pick<SignupDraft, "form" | "selected">): boolean {
  return (
    Object.values(draft.form).some((v) => v.trim() !== "") ||
    Object.keys(draft.selected).length > 0
  );
}

/** Groups that left the form since the draft was saved are dropped. */
export function keepKnownChoices(
  selected: Record<string, SignupChoice>,
  known: ReadonlySet<string>,
): Record<string, SignupChoice> {
  return Object.fromEntries(Object.entries(selected).filter(([id]) => known.has(id)));
}

/** A sign-up made on this phone, so that its number is not lost. */
export interface KeptEntry {
  number: string;
  name: string;
}

/** The old name of the key stays, so that numbers saved on phones before are not lost. */
export function keptEntriesKey(slug: string): string {
  return `moc_invoices:${slug}`;
}

export function parseKeptEntries(raw: string | null): KeptEntry[] {
  if (!raw) return [];
  try {
    const data: unknown = JSON.parse(raw);
    if (!Array.isArray(data)) return [];
    return data
      .filter(isRecord)
      .filter((r) => typeof r.number === "string" && r.number)
      .map((r) => ({
        number: String(r.number),
        name: typeof r.name === "string" ? r.name : "",
      }));
  } catch {
    return [];
  }
}

export function addKeptEntry(list: KeptEntry[], item: KeptEntry): KeptEntry[] {
  return [item, ...list.filter((i) => i.number !== item.number)].slice(0, 20);
}
