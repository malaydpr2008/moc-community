import type { PersonAccess, ScorerChoice } from "@moc-community/api-client";

/** `byName`: the admin found this person, who need not have offered to score (spec 067). */
export type Choice = ScorerChoice & { byName?: boolean };

/** People found by name, as lines of "Give it to". Whoever offered keeps what is known about them. */
export function choicesFrom(found: readonly PersonAccess[], offered: readonly ScorerChoice[], holderId?: string | null): Choice[] {
  const known = new Map(offered.map((p) => [p.id, p]));
  return found
    .filter((p) => p.id !== holderId)
    .map(
      (p) =>
        known.get(p.id) ?? {
          id: p.id,
          name: p.name,
          name_hi: p.name_hi,
          village_unit: p.village_unit,
          village_unit_hi: p.village_unit_hi,
          asked: false,
          // The server looks at it when the match is given, and asks once more.
          plays_then: false,
          // Admins may score several matches at a time.
          scores: Boolean(p.scores) && !p.is_me,
          scores_what: p.is_me ? null : p.scores,
          wants_other: null,
          under_18: p.under_18,
          byName: true,
        },
    );
}
