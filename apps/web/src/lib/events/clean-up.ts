/** Spec 077: what the pages that clean up say about an answer of the server. Nothing here asks it. */

import type { EmptyListsPreview, PastImport, PastImportNumbers } from "@moc-community/api-client";

/** In the order in which it is said. */
const WITH_THE_NAMES = ["entries", "withdrawn", "draws", "matches", "stage", "results", "photos", "lines"] as const;

export type Goes = (typeof WITH_THE_NAMES)[number] | "people" | "teams";

/** What goes, without what is nothing. `people`: also the cards and team pages that are then in no list. */
export function whatGoes(shown: EmptyListsPreview, people: boolean): Goes[] {
  const found: Goes[] = WITH_THE_NAMES.filter((what) => shown[what] > 0);
  if (people && shown.people > 0) found.push("people");
  if (people && shown.teams.length > 0) found.push("teams");
  return found;
}

/** No answer came, but the site may have done it all the same. */
export const notSure = (status: number): boolean => status === 0 || (status >= 502 && status <= 504);

const plain = (text?: string) => (text ?? "").trim().replace(/\s+/g, " ").toLowerCase();

/** Whoever deletes much types the name of the event, in either language. The server looks again. */
export const isNameOf = (typed: string, event: { title?: string; title_hi?: string }): boolean =>
  plain(typed) !== "" && [plain(event.title), plain(event.title_hi)].includes(plain(typed));

export type Said = keyof PastImportNumbers;
const SAID = ["entries", "team_players", "people", "games", "groups", "pages", "changed"] as const satisfies readonly Said[];

/** What there is now of a file that came in. A place in a squad goes with its person, so it is only named alone. */
export function stillThere({ still }: Pick<PastImport, "still">): Said[] {
  const found: Said[] = SAID.filter((what) => still[what] > 0);
  return found.length === 0 && still.squads > 0 ? ["squads"] : found;
}

/** Some of it has gone in another way since: name by name, or all at once. */
export const lessThanCame = (row: PastImport): boolean => SAID.some((what) => row.still[what] < row[what]);
