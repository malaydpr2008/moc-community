/** The participant list by person (spec 038, story 3): one line for each, with all their games. */
import { pickField } from "../pick.ts";
import type { ParticipantSheetRow } from "./sheet-api";

export interface PersonEntry {
  registrationId: string;
  categoryId: string;
  moduleId: string;
  moduleSlug: string;
  /** Pair or team mates, as names. */
  mates: { name: string; name_hi: string }[];
  row: ParticipantSheetRow;
}

export interface SheetPerson {
  /** The person's number, else a key of their own. */
  key: string;
  number: string;
  memberId: string | null;
  name: string;
  name_hi: string;
  village: string;
  village_hi: string;
  isMe: boolean;
  isUnclaimed: boolean;
  claimPending: boolean;
  entries: PersonEntry[];
}

const GONE = new Set(["WITHDRAWN", "DISQUALIFIED"]);

export function peopleFromRows(rows: readonly ParticipantSheetRow[]): SheetPerson[] {
  const people = new Map<string, SheetPerson>();
  for (const row of rows) {
    if (GONE.has(row.status)) continue;
    for (const [i, m] of row.members.entries()) {
      const key = m.person_number || m.member_id || m.team_member_id || `${row.registration_id}:${i}`;
      let person = people.get(key);
      if (!person) {
        person = {
          key,
          number: m.person_number ?? "",
          memberId: m.member_id ?? null,
          name: m.display_name,
          name_hi: m.display_name_hi ?? "",
          village: m.village_unit ?? "",
          village_hi: m.village_unit_hi ?? "",
          isMe: Boolean(m.is_current_user),
          isUnclaimed: Boolean(m.is_unclaimed_guest),
          claimPending: Boolean(m.has_my_pending_claim),
          entries: [],
        };
        people.set(key, person);
      }
      person.entries.push({
        registrationId: row.registration_id,
        categoryId: row.category_id,
        moduleId: row.module_id,
        moduleSlug: row.module_slug,
        mates: row.members
          .filter((_, n) => n !== i)
          .map((o) => ({ name: o.display_name, name_hi: o.display_name_hi ?? "" })),
        row,
      });
    }
  }
  return [...people.values()];
}

export interface SheetTeam {
  registrationId: string;
  name: string;
  name_hi: string;
  isMine: boolean;
  isLocked: boolean;
  people: SheetPerson[];
}

/**
 * The teams of one group by name (spec 065), each with its players. A team without players is
 * there too: it is entered and can be drawn.
 */
export function teamsOf(
  rows: readonly ParticipantSheetRow[],
  people: readonly SheetPerson[],
  categoryId: string,
  locale: string,
): SheetTeam[] {
  const collator = new Intl.Collator(locale === "hi" ? "hi" : "en", { sensitivity: "base", numeric: true });
  return rows
    .filter((r) => r.category_id === categoryId && r.entry_type === "TEAM" && !GONE.has(r.status))
    .map((r) => {
      const mine = people.filter((p) => p.entries.some((e) => e.registrationId === r.registration_id));
      return {
        registrationId: r.registration_id,
        name: r.player_name,
        name_hi: r.player_name_hi ?? "",
        isMine: mine.some((p) => p.isMe),
        isLocked: r.is_locked_for_draw,
        people: sortPeople(mine, locale),
      };
    })
    .sort((a, b) => collator.compare(pickField(locale, a, "name"), pickField(locale, b, "name")));
}

export function sortPeople(people: readonly SheetPerson[], locale: string): SheetPerson[] {
  const collator = new Intl.Collator(locale === "hi" ? "hi" : "en", { sensitivity: "base" });
  const name = (p: SheetPerson) => pickField(locale, p, "name");
  return [...people].sort((a, b) => collator.compare(name(a), name(b)) || a.key.localeCompare(b.key));
}

/** The games of a person, each once: singles and doubles of a game are the same game. */
export function gameNames(person: SheetPerson, locale: string): string[] {
  return [...new Set(person.entries.map((e) => pickField(locale, e.row, "activity_name")))];
}

export interface PeopleQuery {
  text?: string;
  moduleId?: string;
  village?: string;
}

const norm = (s: string) => s.normalize("NFC").toLocaleLowerCase().trim();

/** Every typed word has to be in the name, the village or the number, in either language. */
export function findPeople(people: readonly SheetPerson[], query: PeopleQuery): SheetPerson[] {
  const words = norm(query.text ?? "").split(/\s+/).filter(Boolean);
  const village = norm(query.village ?? "");
  return people.filter((p) => {
    if (query.moduleId && !p.entries.some((e) => e.moduleId === query.moduleId)) return false;
    if (village && norm(p.village) !== village && norm(p.village_hi) !== village) return false;
    const text = norm([p.name, p.name_hi, p.village, p.village_hi, p.number].join(" "));
    return words.every((w) => text.includes(w));
  });
}

/** The villages of these people, for the filter. */
export function villagesOf(people: readonly SheetPerson[], locale: string): { value: string; label: string }[] {
  const found = new Map<string, string>();
  for (const p of people) {
    const value = norm(p.village || p.village_hi);
    if (value && !found.has(value)) found.set(value, pickField(locale, p, "village"));
  }
  return [...found]
    .map(([value, label]) => ({ value, label }))
    .sort((a, b) => a.label.localeCompare(b.label, locale === "hi" ? "hi" : "en"));
}
