/** Spec 032 (FR-011, FR-015): what changed on the "games, fees and dates" screen. */
import { todayIso } from "./dates.ts";

export interface GroupLike {
  id: string;
  registration_open?: boolean;
  max_participants?: number | null;
}

export interface GameLike {
  id: string;
  kind?: string;
  entry_fee_amount?: number;
  entries_close_at?: string | null;
  on_entry_form?: boolean;
  categories?: ReadonlyArray<GroupLike>;
}

export interface GroupDraft {
  open: boolean;
  places: string;
}

export interface GameDraft {
  kind: string;
  fee: string;
  lastDate: string;
  onForm: boolean;
  groups: Record<string, GroupDraft>;
}

/** A last date is a whole day where the community lives; the hour is never shown. */
export function lastDay(iso: string | null | undefined): string {
  if (!iso) return "";
  const at = new Date(iso);
  return Number.isNaN(at.getTime()) ? "" : todayIso(at);
}

/** True when entries stop before the day is over, so saving again makes it the whole day. */
export function endsPartDay(iso: string | null | undefined): boolean {
  if (!iso) return false;
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return false;
  return todayIso(new Date(at.getTime() + 60 * 60_000)) === todayIso(at);
}

export function toDraft(game: GameLike): GameDraft {
  return {
    kind: game.kind ?? "GAME",
    fee: String(game.entry_fee_amount ?? 0),
    lastDate: lastDay(game.entries_close_at),
    onForm: game.on_entry_form !== false,
    groups: Object.fromEntries(
      (game.categories ?? []).map((g) => [
        g.id,
        {
          open: g.registration_open !== false,
          places: g.max_participants == null ? "" : String(g.max_participants),
        },
      ]),
    ),
  };
}

export interface GameChanges {
  game: Record<string, unknown>;
  groups: Record<string, Record<string, unknown>>;
}

const whole = (text: string) => /^\d{1,5}$/.test(text.trim());

/** "fee" or "places" when a number is wrong, else only what differs from what is saved. */
export function changesOf(saved: GameLike, draft: GameDraft): GameChanges | "fee" | "places" {
  if (!whole(draft.fee)) return "fee";
  const before = toDraft(saved);
  const game: Record<string, unknown> = {};
  if (draft.kind !== before.kind) game.kind = draft.kind;
  if (Number(draft.fee) !== Number(before.fee)) game.entry_fee_amount = Number(draft.fee);
  if (draft.lastDate !== before.lastDate || endsPartDay(saved.entries_close_at)) game.entries_close_at = draft.lastDate || null;
  if (draft.onForm !== before.onForm) game.on_entry_form = draft.onForm;
  const groups: GameChanges["groups"] = {};
  for (const [id, group] of Object.entries(draft.groups)) {
    const places = group.places.trim();
    if (places && (!whole(places) || Number(places) < 1)) return "places";
    const old = before.groups[id];
    const change: Record<string, unknown> = {};
    if (group.open !== old?.open) change.registration_open = group.open;
    if (places !== (old?.places ?? "")) change.max_participants = places ? Number(places) : null;
    if (Object.keys(change).length > 0) groups[id] = change;
  }
  return { game, groups };
}

export function hasChanges(changes: GameChanges): boolean {
  return Object.keys(changes.game).length > 0 || Object.keys(changes.groups).length > 0;
}
