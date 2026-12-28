/**
 * Spec 031 Part C: sizes of the printable sheets for the "Cricket innings" result style, worked
 * out from the game's settings so a 6, 8 or 10 over match gets the right grid. Pure: tested in
 * plain Node (innings-sheet.test.ts).
 */

/** Ball boxes in one over row: 6 balls plus 3 spare for wides and no-balls. */
export const BALL_BOXES = 9;

export const SUPER_OVER = { overs: 1, wickets: 2, batters: 3, bowlers: 1 } as const;

export interface InningsSheetSize {
  battingRows: number;
  bowlingRows: number;
}

function whole(value: unknown, fallback: number, low: number, high: number): number {
  const n = Math.trunc(Number(value));
  return Number.isFinite(n) && n >= low && n <= high ? n : fallback;
}

/**
 * One innings: a batting row per player of the side, and a bowling row per bowler who could bowl
 * (each may bowl a fifth of the overs, rounded up; at least five).
 */
export function inningsSheetSize(overs: unknown, playing: unknown): InningsSheetSize {
  const o = whole(overs, 10, 1, 50);
  const p = whole(playing, 11, 2, 15);
  const maxPerBowler = Math.max(1, Math.ceil(o / 5));
  return { battingRows: p, bowlingRows: Math.min(p, Math.max(5, Math.ceil(o / maxPerBowler))) };
}

/** The height of a page, and what an innings needs of it besides its lines, in CSS pixels. Measured with long names. */
const ROOM = 1046;
const REST = { one: 402, both: 500 };
/** Extras, total and wickets stand below the bowlers, and take so much more than the head of the other table. */
const BELOW_BOWLERS = 130;
/** What the parts of the sheet give up when they stand closer together: all of them, and the box below the bowlers. */
const CLOSER = { rest: 40, box: 10 };

export interface InningsLines {
  /** Heights of a line for an over, and of one for a player. */
  over: 28 | 24 | 20 | 18;
  player: 24 | 20;
  close: boolean;
}

const LINES: readonly InningsLines[] = [
  { over: 28, player: 24, close: false },
  { over: 24, player: 24, close: false },
  { over: 20, player: 24, close: false },
  { over: 20, player: 20, close: true },
  { over: 18, player: 20, close: true },
];

/** The highest lines with which an innings stays on one page. What needs two pages anyway gets high lines. */
export function inningsLines(overs: number, { battingRows, bowlingRows }: InningsSheetSize, inBoth: boolean): InningsLines {
  const fits = ({ over, player, close }: InningsLines) =>
    (inBoth ? REST.both : REST.one) -
      (close ? CLOSER.rest : 0) +
      overs * over +
      Math.max(battingRows * player, bowlingRows * player + BELOW_BOWLERS - (close ? CLOSER.box : 0)) <=
    ROOM;
  return LINES.find(fits) ?? LINES[0];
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

/** A match's key on the print page: its number is only unique within its group. */
export function printMatchKey(groupId: string, matchNumber: number): string {
  return `${groupId}:${matchNumber}`;
}
