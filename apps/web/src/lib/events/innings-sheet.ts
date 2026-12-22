/**
 * Spec 031 Part C: sizes of the printable sheets for the "Cricket innings" result style, worked
 * out from the game's settings so a 6, 8 or 10 over match gets the right grid. Pure: tested in
 * plain Node (innings-sheet.test.ts).
 */

/** Ball boxes in one over row: 6 balls plus 3 spare for wides and no-balls. */
export const BALL_BOXES = 9;

export const SUPER_OVER = { overs: 1, wickets: 2, batters: 3, bowlers: 1 } as const;

export interface InningsSheetSize {
  overRows: number;
  battingRows: number;
  bowlingRows: number;
  /** Over rows per printed page, so the grid never splits across a page break mid-over. */
  overRowsPerPage: number;
}

function whole(value: unknown, fallback: number, low: number, high: number): number {
  const n = Math.trunc(Number(value));
  return Number.isFinite(n) && n >= low && n <= high ? n : fallback;
}

/**
 * One innings: an over row per over, a batting row per player of the side, and a bowling row
 * per bowler who could bowl (each may bowl a fifth of the overs, rounded up; at least five).
 */
export function inningsSheetSize(overs: unknown, playing: unknown): InningsSheetSize {
  const o = whole(overs, 10, 1, 50);
  const p = whole(playing, 11, 2, 15);
  const maxPerBowler = Math.max(1, Math.ceil(o / 5));
  return {
    overRows: o,
    battingRows: p,
    bowlingRows: Math.min(p, Math.max(5, Math.ceil(o / maxPerBowler))),
    overRowsPerPage: o <= 12 ? o : 10,
  };
}

/** Lines on a team sheet: every squad player, then blank lines up to the squad maximum. */
export function teamSheetLines(squadSize: number, squadMax: unknown, playing: unknown): number {
  const p = whole(playing, 11, 2, 15);
  const max = whole(squadMax, p + 4, p, 30);
  return Math.max(squadSize, max);
}

/** The game's overs per side and players per side, from its settings. */
export function inningsGameSettings(config: Record<string, unknown> | null | undefined): {
  overs: number;
  playing: number;
} {
  return {
    overs: whole(config?.overs_per_side, 10, 1, 50),
    playing: whole(config?.players_per_team, 11, 2, 15),
  };
}

interface PrintableMatch {
  match_number: number;
  is_bye?: boolean;
}
interface PrintableGroup<M extends PrintableMatch> {
  id: string;
  matches: M[];
}

/** A match's key on the print page: its number is only unique within its group. */
export function printMatchKey(groupId: string, matchNumber: number): string {
  return `${groupId}:${matchNumber}`;
}

/** Every match that has sheets to print (a BYE has none), with its group. */
export function printableMatches<M extends PrintableMatch, G extends PrintableGroup<M>>(
  groups: Array<G & PrintableGroup<M>>,
): Array<{ key: string; group: G; match: M }> {
  return groups.flatMap((group) =>
    group.matches
      .filter((m) => !m.is_bye)
      .map((match) => ({ key: printMatchKey(group.id, match.match_number), group, match })),
  );
}

/** Only the chosen match, in its group; no groups when it isn't one of these. */
export function onlyMatch<M extends PrintableMatch, G extends PrintableGroup<M>>(
  groups: Array<G & PrintableGroup<M>>,
  key: string,
): G[] {
  return groups
    .map((g) => ({ ...g, matches: g.matches.filter((m) => !m.is_bye && printMatchKey(g.id, m.match_number) === key) }))
    .filter((g) => g.matches.length > 0);
}
