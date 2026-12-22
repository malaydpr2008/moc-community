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
