import type { Coverage, FestivalDetail, FestivalSections, LiveFeed } from "@moc-community/api-client";

import { CARDS } from "@/lib/events/coverage";
import { coveragePath } from "@/lib/events/coverage-api";
import { belowOf, type BelowAnswer } from "@/lib/events/event-below";
import { fetchPublicJson, getSite } from "@/lib/site/server";

/**
 * The event that goes on below a match, a photo, winners or news (spec 075, step 2), with its first cards and scores,
 * so that they are there with the very first picture. The choice for the front page is also the one for this.
 */
export async function eventBelow(slug: string): Promise<BelowAnswer> {
  const path = `/api/v1/festivals/${encodeURIComponent(slug)}`;
  const [site, detail] = await Promise.all([getSite(), fetchPublicJson<FestivalDetail>(`${path}/`, 30)]);
  if (site.coverage === "hide") return null;
  if (!detail) return "ask";
  const below = belowOf(detail, site.coverage);
  if (!below) return null;
  const [sections, first, feed] = await Promise.all([
    fetchPublicJson<FestivalSections>(`${path}/sections/`, 30),
    fetchPublicJson<Coverage>(coveragePath(slug, { limit: CARDS }), 15),
    below.plan.phase === "after" ? null : fetchPublicJson<LiveFeed>(`${path}/live/`, 10),
  ]);
  return { ...below, schedule: Boolean(sections?.schedule), first, feed };
}
