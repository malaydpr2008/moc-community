import type { Metadata } from "next";
import type { CategoryWinners, FestivalDetail, FestivalSections, NewsPage } from "@moc-community/api-client";

import { EventHome } from "@/components/domain/event-site/event-home";
import { newsListPath } from "@/lib/events/news-api";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  return buildFestivalMetadata(locale, slug);
}

/** The same first page as the site's own while the event is the current one. */
export default async function EventPage({ params }: { params: Promise<{ locale: string; slug: string }> }) {
  const { slug } = await params;
  const path = `/api/v1/festivals/${encodeURIComponent(slug)}`;
  const [detail, sections] = await Promise.all([
    fetchPublicJson<FestivalDetail>(`${path}/`, 30),
    fetchPublicJson<FestivalSections>(`${path}/sections/`, 30),
  ]);
  const [winners, news] = await Promise.all([
    sections?.winners ? fetchPublicJson<CategoryWinners[]>(`${path}/winners/`, 30) : null,
    sections?.news ? fetchPublicJson<NewsPage>(newsListPath(slug), 15) : null,
  ]);
  return (
    <EventHome
      slug={detail?.slug ?? slug}
      initial={detail}
      sections={sections}
      winners={winners ?? []}
      news={news?.posts}
    />
  );
}
