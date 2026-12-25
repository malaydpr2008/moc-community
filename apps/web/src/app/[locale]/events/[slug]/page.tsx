import type { Metadata } from "next";
import type { FestivalDetail, FestivalSections } from "@moc-community/api-client";

import { EventHome } from "@/components/domain/event-site/event-home";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { eventFirst } from "@/lib/site/event-first";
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
  return <EventHome slug={detail?.slug ?? slug} {...await eventFirst(slug, detail, sections)} />;
}
