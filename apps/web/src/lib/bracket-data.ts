/** Spec 012 Part B: one group's bracket, read on the server for the public page and its preview image. */

import type { CategoryDetail, FestivalDetail } from "@moc-community/api-client";

import { pickField } from "./pick";
import { fetchPublicJson } from "./site/server";

export type BracketData = {
  festival: FestivalDetail;
  category: CategoryDetail;
  eventTitle: string;
  gameName: string;
  moduleSlug: string;
  groupName: string;
};

export async function loadBracket(
  locale: string,
  slug: string,
  categoryId: string,
): Promise<BracketData | null> {
  const [festival, category] = await Promise.all([
    fetchPublicJson<FestivalDetail>(
      `/api/v1/festivals/${encodeURIComponent(slug)}/`,
      30,
    ),
    fetchPublicJson<CategoryDetail>(
      `/api/v1/categories/${encodeURIComponent(categoryId)}/`,
      30,
    ),
  ]);
  if (!festival || festival.is_published === false || !category) return null;
  const game = festival.modules.find((m) => m.id === category.module_id);
  if (!game) return null;
  return {
    festival,
    category,
    eventTitle: pickField(locale, festival, "title"),
    gameName: pickField(locale, game, "name"),
    moduleSlug: game.slug ?? "",
    groupName: pickField(locale, category, "name"),
  };
}
