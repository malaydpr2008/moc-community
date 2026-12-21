import { pick } from "../pick.ts";

export interface NamedActivityOption {
  id: string;
  name: string;
  name_hi?: string | null;
}

export interface NamedCategoryOption {
  id: string;
  module_id: string;
  name: string;
  name_hi?: string | null;
}

export interface CategoryOptionGroup {
  activityId: string;
  activityLabel: string;
  options: Array<{
    id: string;
    label: string;
    fullLabel: string;
  }>;
}

/**
 * Format one category option with its parent game/activity name beside it so identical
 * group names across different activities are unambiguous in closed and open `<select>` menus.
 */
export function formatCategoryOptionLabel(
  locale: string,
  category: NamedCategoryOption,
  activitiesById: ReadonlyMap<string, NamedActivityOption>,
): string {
  const categoryLabel = pick(locale, category.name, category.name_hi);
  const activity = activitiesById.get(category.module_id);
  const activityLabel = activity ? pick(locale, activity.name, activity.name_hi) : "";
  if (!activityLabel) return categoryLabel;
  if (!categoryLabel) return activityLabel;
  return `${activityLabel} — ${categoryLabel}`;
}

/**
 * Group compatible categories by their parent game/activity, preserving activity order
 * and providing bilingual labels for both `<optgroup>` and `<option>`.
 */
export function groupCategoriesByActivity(
  locale: string,
  categories: readonly NamedCategoryOption[],
  activities: readonly NamedActivityOption[],
): CategoryOptionGroup[] {
  const activitiesById = new Map<string, NamedActivityOption>();
  const activityOrder = new Map<string, number>();
  activities.forEach((act, idx) => {
    activitiesById.set(act.id, act);
    activityOrder.set(act.id, idx);
  });

  const groupsByActivity = new Map<string, CategoryOptionGroup>();
  for (const cat of categories) {
    const activity = activitiesById.get(cat.module_id);
    const activityLabel = activity ? pick(locale, activity.name, activity.name_hi) : "";
    const label = pick(locale, cat.name, cat.name_hi);
    const fullLabel = formatCategoryOptionLabel(locale, cat, activitiesById);

    let group = groupsByActivity.get(cat.module_id);
    if (!group) {
      group = {
        activityId: cat.module_id,
        activityLabel,
        options: [],
      };
      groupsByActivity.set(cat.module_id, group);
    }
    group.options.push({ id: cat.id, label, fullLabel });
  }

  return Array.from(groupsByActivity.values()).sort((a, b) => {
    const orderA = activityOrder.get(a.activityId) ?? Number.MAX_SAFE_INTEGER;
    const orderB = activityOrder.get(b.activityId) ?? Number.MAX_SAFE_INTEGER;
    return orderA - orderB;
  });
}
