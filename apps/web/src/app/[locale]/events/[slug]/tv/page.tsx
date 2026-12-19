import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import type { FestivalList } from "@moc-community/api-client";

import { TvMode } from "@/components/domain/live/tv-mode";
import { pickField } from "@/lib/pick";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "live.tv" });
  return { ...(await buildFestivalMetadata(locale, slug, { path: "tv", title: t("title") })), robots: { index: false } };
}

/** Spec 019 US6: the venue's TV or projector view (full screen over the site). */
export default async function EventTvPage({ params }: { params: Promise<{ locale: string; slug: string }> }) {
  const { locale, slug } = await params;
  const festival = await fetchPublicJson<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, 30);
  return <TvMode slug={slug} title={pickField(locale, festival, "title")} />;
}
