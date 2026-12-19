import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ResultsView } from "@/components/domain/event-site/event-sections";
import { buildFestivalMetadata } from "@/lib/seo/metadata";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "site.sections" });
  return buildFestivalMetadata(locale, slug, { path: "results", title: t("results") });
}

export default async function EventResultsPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <ResultsView slug={slug} />;
}
