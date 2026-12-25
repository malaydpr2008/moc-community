import type { CategoryWinners, Coverage, FestivalDetail, FestivalSections, LiveFeed, NewsPage } from "@moc-community/api-client";

import { CARDS } from "@/lib/events/coverage";
import { coveragePath } from "@/lib/events/coverage-api";
import { homePlan } from "@/lib/events/event-home";
import { newsListPath } from "@/lib/events/news-api";
import { fetchPublicJson, getSite } from "@/lib/site/server";

/**
 * What the first page of an event carries with it, so that it is there with the very first picture. On event
 * days the coverage (spec 075), on other days the winners and the news.
 */
export async function eventFirst(slug: string, detail: FestivalDetail | null, sections: FestivalSections | null) {
  const path = `/api/v1/festivals/${encodeURIComponent(slug)}`;
  const covers = detail !== null && homePlan(detail, sections).phase === "during" && (await getSite()).coverageFrontPage;
  const [winners, news, coverage, feed] = await Promise.all([
    !covers && sections?.winners ? fetchPublicJson<CategoryWinners[]>(`${path}/winners/`, 30) : null,
    !covers && sections?.news ? fetchPublicJson<NewsPage>(newsListPath(slug), 15) : null,
    covers ? fetchPublicJson<Coverage>(coveragePath(slug, { limit: CARDS }), 15) : null,
    covers ? fetchPublicJson<LiveFeed>(`${path}/live/`, 10) : null,
  ]);
  return { initial: detail, sections, winners: winners ?? [], news: news?.posts, coverage, feed, begin: Date.now() };
}
