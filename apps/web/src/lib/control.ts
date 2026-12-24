import type { ControlBoard, ControlDone, ControlItem, ControlKind, ControlNeed, ControlPlace } from "@moc-community/api-client";

import { announcedFor } from "./control-matches.ts";
import type { LocalOutboxItem } from "./offline/db.ts";

/** Spec 046: what Control shows while taps still wait on this phone, and small rules of its pages. */

export interface WaitingTap {
  mutation_id: string;
  entity_id: string;
  payload: Record<string, unknown>;
  summary: string;
  created_at: string;
}

/** This phone started the match without internet: the start goes out first, so points may follow it. */
export function startWaits(
  taps: readonly Pick<LocalOutboxItem, "entity_type" | "entity_id" | "status" | "payload">[],
  matchId: string,
): boolean {
  const open = taps.filter((x) => x.entity_type === "ControlAction" && (x.status === "QUEUED" || x.status === "RETRYING"));
  const undone = new Set(open.filter((x) => x.payload.undone === true).map((x) => x.entity_id));
  return open.some((x) => x.payload.kind === "START" && x.payload.match_id === matchId && !undone.has(x.entity_id));
}

export type ShownAction = ControlDone & { waiting?: boolean };
export type ShownBoard = Omit<ControlBoard, "actions"> & { actions: ShownAction[] };

// A board that an older version kept on this phone does not have the limits yet.
const TOO_LONG = 4 / 3;

const minutesBetween = (from: string, to: number) => Math.floor((to - Date.parse(from)) / 60_000);

const moved = (iso: string | null, minutes: number) =>
  iso ? new Date(Date.parse(iso) + minutes * 60_000).toISOString() : iso;

/** Minutes beyond what this game usually takes, once that is clearly too long. */
export function minutesOver(item: Pick<ControlItem, "status" | "started_at" | "usual_minutes" | "long_after">, now: number): number {
  if (item.status !== "LIVE" || !item.started_at) return 0;
  const runs = minutesBetween(item.started_at, now);
  return runs >= (item.long_after ?? item.usual_minutes * TOO_LONG) ? runs - item.usual_minutes : 0;
}

/** What a place shows first, and what comes after it. */
export function nowAndNext(place: ControlPlace): { now: ControlItem | null; next: ControlItem | null } {
  const live = place.items.find((i) => i.status === "LIVE") ?? null;
  const ready = place.items.filter((i) => i.status === "READY");
  return live ? { now: live, next: ready[0] ?? null } : { now: ready[0] ?? null, next: ready[1] ?? null };
}

/** For "Start early": the next one of every place where nothing runs, the soonest first. */
export function canStartNow(places: readonly ControlPlace[]): { place: ControlPlace; item: ControlItem }[] {
  return places
    .flatMap((place) => {
      const { now } = nowAndNext(place);
      return now && now.status === "READY" && now.sides_known ? [{ place, item: now }] : [];
    })
    .sort((a, b) => (a.item.planned_at ?? "9").localeCompare(b.item.planned_at ?? "9"));
}

/** Matches where somebody may be missing: ready or already called, on any place. */
export function openMatches(places: readonly ControlPlace[]): { place: ControlPlace; item: ControlItem }[] {
  return places
    .flatMap((place) =>
      place.items
        .filter((item) => item.kind === "MATCH" && item.sides_known)
        .slice(0, 3)
        .map((item) => ({ place, item })),
    )
    .sort((a, b) => (a.item.planned_at ?? "9").localeCompare(b.item.planned_at ?? "9"));
}

/** Whoever only starts matches enters no result (ADR 0021). A copy from before has no word about it. */
export const mayFinish = (item: ControlItem): boolean => item.may_finish !== false;

export function findItem(places: readonly ControlPlace[], id: string) {
  for (const place of places) {
    const item = place.items.find((i) => i.id === id);
    if (item) return { place, item };
  }
  return null;
}

/** How many of today's items of these places would move. Finals stay unless the organizer says so. */
export function howManyMove(
  places: readonly ControlPlace[],
  key: string | null,
  finals: boolean,
  sameDay: (iso: string) => boolean,
): number {
  return places
    .filter((p) => !key || p.key === key)
    .reduce(
      (n, p) =>
        n +
        p.items.filter((i) => i.status === "READY" && i.planned_at && sameDay(i.planned_at) && (finals || !i.is_final)).length +
        (p.more_today?.count ?? 0) +
        (finals ? (p.more_today?.finals ?? 0) : 0),
      0,
    );
}

/** When the last match of today ends by the plan, if these places move by so many minutes. 0: the plan as it is. */
export function dayEnds(
  places: readonly ControlPlace[],
  key: string | null,
  finals: boolean,
  minutes: number,
  sameDay: (iso: string) => boolean,
): string | null {
  const ends = places.flatMap((p) => {
    const by = !key || p.key === key ? minutes : 0;
    const more = p.more_today;
    return [
      ...p.items
        .filter((i) => i.status !== "ASIDE" && i.planned_at && sameDay(i.planned_at))
        .map((i) => Date.parse(i.planned_at ?? "") + (i.usual_minutes + (i.status === "READY" && (finals || !i.is_final) ? by : 0)) * 60_000),
      ...(more?.ends_at ? [Date.parse(more.ends_at) + by * 60_000] : []),
      ...(more?.finals_end_at ? [Date.parse(more.finals_end_at) + (finals ? by : 0) * 60_000] : []),
    ];
  });
  return ends.length ? new Date(Math.max(...ends)).toISOString() : null;
}

/** Where the black button would lie on other buttons, or lead to the page itself. */
export function hidesControlButton(pathname: string): boolean {
  return /\/(control|admins|digitize|volunteers)$|^\/work\/(score|scorecard|judge|stage|podium|lineup)\//.test(pathname);
}

/** The order of taps gives the places; a second tap takes one back and the others move up. */
export function tapPlace(order: readonly string[], id: string, most = 10): string[] {
  if (order.includes(id)) return order.filter((x) => x !== id);
  return order.length < most ? [...order, id] : [...order];
}

/** So many minutes before play the first page asks to call a match. */
export const SOON_MINUTES = 15;

/**
 * The next match of each place whose planned time is near or over and that nobody announced yet, or that was
 * announced and still has nobody to score it. It is only a list: nothing rings because of the time (spec 057).
 */
export function startsSoon(
  board: Pick<ControlBoard, "places">,
  now: number,
  givesScorers: boolean,
): { item: ControlItem; place: ControlPlace }[] {
  return board.places
    .flatMap((place) => {
      const item = place.items.find((i) => i.kind === "MATCH" && i.status === "READY" && i.sides_known);
      if (!item?.planned_at) return [];
      if (Date.parse(item.planned_at) > now + SOON_MINUTES * 60_000) return [];
      return !item.soon_at || (givesScorers && !item.scorer) ? [{ item, place }] : [];
    })
    .sort((a, b) => (a.item.planned_at ?? "").localeCompare(b.item.planned_at ?? ""));
}

export type NeedTab = "mine" | "all";

/** "Mine" is what this event admin hears of first; the others see it a few minutes later. */
export function needsFor(board: Pick<ControlBoard, "needs" | "rights">, tab: NeedTab): ControlNeed[] {
  const area = board.rights.area;
  const list = tab === "mine" && area ? board.needs.filter((n) => n.area === area) : [...board.needs];
  return list.sort((a, b) => a.since.localeCompare(b.since));
}

/** Whole days from today (community dates, YYYY-MM-DD) until the event. */
export function daysUntil(start: string | null, today: string): number | null {
  if (!start) return null;
  return Math.round((Date.parse(`${start}T00:00:00Z`) - Date.parse(`${today}T00:00:00Z`)) / 86_400_000);
}

// ---- What waits on this phone -------------------------------------------------------------------

function finish(place: ControlPlace, id: string): ControlPlace {
  if (!place.items.some((i) => i.id === id)) return place;
  return {
    ...place,
    items: place.items.filter((i) => i.id !== id),
    left: Math.max(0, place.left - 1),
    done: place.done + 1,
  };
}

const withItem = (place: ControlPlace, id: string, change: Partial<ControlItem>): ControlPlace => ({
  ...place,
  items: place.items.map((i) => (i.id === id ? { ...i, ...change } : i)),
});

function shifted(place: ControlPlace, minutes: number, finals: boolean): ControlPlace {
  const more = place.more_today;
  return {
    ...place,
    ...(more && {
      more_today: {
        ...more,
        ends_at: moved(more.ends_at, minutes),
        finals_end_at: finals ? moved(more.finals_end_at, minutes) : more.finals_end_at,
      },
    }),
    items: place.items.map((i) =>
      i.status === "READY" && (finals || !i.is_final) ? { ...i, planned_at: moved(i.planned_at, minutes) } : i,
    ),
  };
}

function applied(board: ShownBoard, tap: WaitingTap): ShownBoard {
  const p = tap.payload;
  const kind = p.kind as ControlKind;
  const data = (p.data ?? {}) as Record<string, unknown>;
  const at = String(p.made_at ?? tap.created_at);
  const id = String(p.match_id ?? p.performance_id ?? p.category_id ?? p.module_id ?? "");
  const found = findItem(board.places, id);
  const change = (fn: (place: ControlPlace) => ControlPlace): ShownBoard => ({
    ...board,
    places: board.places.map((place) => (found && place.key === found.place.key ? fn(place) : place)),
  });
  let next = board;

  if (kind === "SHIFT") {
    const key = data.place ? String(data.place) : null;
    next = {
      ...board,
      places: board.places.map((place) =>
        !key || place.key === key
          ? shifted(place, Number(data.minutes) || 0, Boolean(data.finals) && board.rights.manages)
          : place,
      ),
    };
  } else if (kind === "BREAK") {
    next = { ...board, pause: { title: String(data.title ?? ""), title_hi: String(data.title_hi ?? ""), since: at } };
  } else if (kind === "GO_ON") {
    next = { ...board, pause: null };
  } else if (kind === "PUBLISH") {
    next = {
      ...board,
      places: board.places.map((place) => (place.category_id === id ? { ...place, winners_ready: false } : place)),
    };
  } else if (kind === "START" && p.module_id && !found) {
    // Races start with their game, not one by one.
    next = {
      ...board,
      places: board.places.map((place) =>
        place.module_id === id && place.kind === "RACE"
          ? { ...place, items: place.items.map((i) => ({ ...i, status: "LIVE" as const, started_at: at })) }
          : place,
      ),
    };
  } else if (found && kind === "START") {
    next = change((place) => {
      let out = place;
      if (found.item.kind === "PERFORMANCE") {
        // One person is on the stage at a time.
        for (const other of place.items) if (other.status === "LIVE" && other.id !== id) out = finish(out, other.id);
      }
      out = withItem(out, id, { status: "LIVE", started_at: at });
      const early =
        data.after === "EARLIER" && found.item.planned_at ? -minutesBetween(found.item.planned_at, Date.parse(at)) : 0;
      return early > 0 ? shifted(out, -early, false) : out;
    });
  } else if (found && (kind === "RESULT" || kind === "PODIUM")) {
    next = change((place) => finish(place, id));
  } else if (found && kind === "DONE") {
    next = change((place) => {
      const out = finish(place, id);
      const following = data.next ? out.items.find((i) => i.status === "READY") : undefined;
      return following ? withItem(out, following.id, { status: "LIVE", started_at: at }) : out;
    });
  } else if (found && kind === "NOT_HERE") {
    next = change((place) =>
      data.side === "BOTH" ? withItem(place, id, { status: "ASIDE", started_at: null, ready_at: null, soon_at: null }) : finish(place, id),
    );
  } else if (found && kind === "READY") {
    next = change((place) => withItem(place, id, { ready_at: at, soon_at: announcedFor(at, data.minutes) }));
  } else if (found && kind === "BACK") {
    next = change((place) => withItem(place, id, { status: "READY" }));
  }

  // Once somebody did something about it, it does not need anybody any more.
  const answered = kind === "CALL_BOTH" || kind === "READY" ? "" : id;
  return {
    ...next,
    needs: next.needs.filter((n) => !answered || n.item_id !== answered),
    actions: [
      {
        id: tap.entity_id,
        kind,
        label: tap.summary,
        data,
        who: "",
        at,
        undone: false,
        waiting: true,
      },
      ...next.actions,
    ],
  };
}

/** The board from the server with everything that this phone did meanwhile. */
export function withWaiting(board: ControlBoard, taps: readonly WaitingTap[]): ShownBoard {
  const undone = new Set(taps.filter((x) => x.payload.undone === true).map((x) => x.entity_id));
  const known = new Set(board.actions.map((a) => a.id));
  let out: ShownBoard = {
    ...board,
    actions: board.actions.map((a) => (undone.has(a.id) ? { ...a, undone: true, waiting: true } : a)),
  };
  const ordered = [...taps].sort((a, b) => a.created_at.localeCompare(b.created_at));
  for (const tap of ordered) {
    if (tap.payload.undone === true || undone.has(tap.entity_id) || known.has(tap.entity_id)) continue;
    if (tap.payload.festival_id !== board.festival_id) continue;
    out = applied(out, tap);
  }
  const running = out.places.filter((p) => p.items.some((i) => i.status === "LIVE")).length;
  const more = out.places.reduce((n, p) => n + p.done, 0) - board.places.reduce((n, p) => n + p.done, 0);
  return { ...out, live: running, done: board.done + more };
}
