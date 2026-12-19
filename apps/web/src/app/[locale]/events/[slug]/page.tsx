import type { Metadata } from "next";
import type { FestivalList } from "@moc-community/api-client";

import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";
import { FestivalHubClient } from "./FestivalHubClient";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  return buildFestivalMetadata(locale, slug);
}

export default async function FestivalHubPage({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { slug } = await params;
  const festival = await fetchPublicJson<FestivalList>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/`,
    30,
  );
  // The mini-site layout shows the header for a published event.
  return <FestivalHubClient withHeader={!festival || festival.is_published === false} />;
}
