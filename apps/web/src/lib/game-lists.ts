/** Spec 066: the lists of one game, in one place, however they were made. */

export interface GameList {
  id: string;
  name?: string;
  entry_type?: string;
  gender_filter?: string;
  age_min?: number | null;
  age_max?: number | null;
  division_id?: string | null;
  module_signature?: string;
  registrations_count?: number;
}

/** A list for everybody: no gender, no age, and not one side of "men, women, mixed". */
export function isCommonList(list: GameList): boolean {
  return (
    !list.gender_filter &&
    list.age_min == null &&
    list.age_max == null &&
    !list.division_id &&
    !(list.module_signature ?? "").includes("group:")
  );
}

/** Lists for everybody that stand beside special lists of the same kind: people can choose the wrong one. */
export function doubledLists<T extends GameList>(lists: readonly T[]): T[] {
  return lists.filter(
    (list) => isCommonList(list) && lists.some((other) => other.entry_type === list.entry_type && !isCommonList(other)),
  );
}

interface Block {
  id: string;
  dimension: string;
  entry_type: string;
  is_default_neutral: boolean;
}

/** The building blocks of one common list: the game's own kind of entry, any age, no group. */
export function commonListBlocks(blocks: readonly Block[], entryKind: string): { formatId: string; ageTierId: string | null } | null {
  const format = blocks.find((b) => b.dimension === "FORMAT" && b.entry_type === entryKind);
  if (!format) return null;
  return {
    formatId: format.id,
    ageTierId: blocks.find((b) => b.dimension === "AGE_TIER" && b.is_default_neutral)?.id ?? null,
  };
}
