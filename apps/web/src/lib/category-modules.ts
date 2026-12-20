/**
 * Spec 022 US1: pure combination preview and bilingual naming for CategoryModule building blocks.
 * No runtime imports so Node can test this directly.
 */

export type ModuleDimension = "FORMAT" | "GROUP" | "AGE_TIER";

export interface CategoryModuleLite {
  id: string;
  dimension: ModuleDimension;
  slug: string;
  name: string;
  name_hi: string;
  entry_type: string;
  gender: string;
  age_min: number | null;
  age_max: number | null;
  is_default_neutral: boolean;
  active?: boolean;
  display_order?: number;
}

export interface CombinationPreview {
  key: string;
  signature: string;
  formatId: string | null;
  groupId: string | null;
  ageTierId: string | null;
  name: string;
  nameHi: string;
  entryType: string;
  alreadyExists: boolean;
}

/** Canonical signature matching apps/api/events/services/category_modules.py. */
export function buildModuleSignature(
  formatMod: CategoryModuleLite | null,
  groupMod: CategoryModuleLite | null,
  ageMod: CategoryModuleLite | null,
): string {
  const parts: string[] = [];
  if (ageMod) parts.push(`age:${ageMod.slug}`);
  if (formatMod) parts.push(`format:${formatMod.slug}`);
  if (groupMod) parts.push(`group:${groupMod.slug}`);
  return parts.sort().join("|");
}

/** Build plain bilingual names in order [Age tier] [Group] [Play format], omitting neutral defaults when combined. */
export function combineModuleNames(
  formatMod: CategoryModuleLite | null,
  groupMod: CategoryModuleLite | null,
  ageMod: CategoryModuleLite | null,
): { name: string; nameHi: string } {
  const ordered = [ageMod, groupMod, formatMod].filter((m): m is CategoryModuleLite => Boolean(m));
  if (ordered.length === 0) return { name: "", nameHi: "" };
  const nonNeutral = ordered.filter((m) => !m.is_default_neutral);
  const chosen = nonNeutral.length > 0 ? nonNeutral : ordered;

  const enParts = chosen.map((m) => (m.name || m.name_hi).trim()).filter(Boolean);
  const hiParts = chosen.map((m) => (m.name_hi || m.name).trim()).filter(Boolean);
  return {
    name: enParts.join(" ").slice(0, 120),
    nameHi: hiParts.join(" ").slice(0, 120),
  };
}

/** Generate cartesian combinations across selected Play formats × Groups × Age tiers. */
export function generateCombinations(input: {
  formats: CategoryModuleLite[];
  groups: CategoryModuleLite[];
  ageTiers: CategoryModuleLite[];
  existingSignatures?: ReadonlySet<string>;
  fallbackEntryType?: string;
}): CombinationPreview[] {
  const { formats, groups, ageTiers, existingSignatures = new Set(), fallbackEntryType = "SOLO" } = input;
  if (!formats.length && !groups.length && !ageTiers.length) return [];

  const fmtList: Array<CategoryModuleLite | null> = formats.length ? formats : [null];
  const grpList: Array<CategoryModuleLite | null> = groups.length ? groups : [null];
  const ageList: Array<CategoryModuleLite | null> = ageTiers.length ? ageTiers : [null];

  const out: CombinationPreview[] = [];
  const seen = new Set<string>();

  for (const ageMod of ageList) {
    for (const groupMod of grpList) {
      for (const formatMod of fmtList) {
        const signature = buildModuleSignature(formatMod, groupMod, ageMod);
        if (!signature || seen.has(signature)) continue;
        seen.add(signature);
        const { name, nameHi } = combineModuleNames(formatMod, groupMod, ageMod);
        if (!name && !nameHi) continue;
        out.push({
          key: signature,
          signature,
          formatId: formatMod?.id ?? null,
          groupId: groupMod?.id ?? null,
          ageTierId: ageMod?.id ?? null,
          name,
          nameHi,
          entryType: formatMod?.entry_type || fallbackEntryType,
          alreadyExists: existingSignatures.has(signature),
        });
      }
    }
  }
  return out;
}
