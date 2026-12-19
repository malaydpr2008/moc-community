import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { InfoView } from "@/components/domain/live/info-view";
import { buildFestivalMetadata } from "@/lib/seo/metadata";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "site.sections" });
  return buildFestivalMetadata(locale, slug, { path: "info", title: t("info") });
}

export default async function EventInfoPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <InfoView slug={slug} />;
}
