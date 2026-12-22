/**
 * Spec 033 (FR-021): after the first check of a sheet, rows that break a rule are left out by
 * themselves, so everyone else can be imported and staff decide about the rest.
 */

export type HeldReason = "problem" | "gender" | "limit";

export interface HeldRowLike {
  row_key: string;
  person_key?: string;
  registration_action: string;
  problems: ReadonlyArray<{ code: string }>;
  warnings: ReadonlyArray<{ code: string }>;
}

const ADDS = new Set(["new", "looking_for_partner", "pair_linked"]);

/**
 * Which rows to leave out, and why. When a person is over the limit, all their new rows wait: the
 * sheet does not say which game they would give up.
 */
export function rowsToHold(rows: readonly HeldRowLike[]): Map<string, HeldReason> {
  const over = new Set(
    rows
      .filter((r) => r.person_key && r.warnings.some((w) => w.code === "cap_exceeded"))
      .map((r) => r.person_key),
  );
  const held = new Map<string, HeldReason>();
  for (const row of rows) {
    if (row.problems.length > 0) held.set(row.row_key, "problem");
    else if (!ADDS.has(row.registration_action)) continue;
    else if (row.warnings.some((w) => w.code === "eligibility_gender")) {
      held.set(row.row_key, "gender");
    } else if (
      over.has(row.person_key) ||
      row.warnings.some((w) => w.code === "cap_exceeded")
    ) {
      held.set(row.row_key, "limit");
    }
  }
  return held;
}

/** One text for each row of the sheet; one sheet row can hold several entries. */
export function reasonsBySheetRow(
  held: ReadonlyArray<{ sourceRow: number; text: string }>,
): Record<string, string> {
  const texts = new Map<number, Set<string>>();
  for (const { sourceRow, text } of held) {
    const known = texts.get(sourceRow) ?? new Set<string>();
    known.add(text);
    texts.set(sourceRow, known);
  }
  return Object.fromEntries([...texts].map(([row, all]) => [String(row), [...all].join("; ")]));
}
