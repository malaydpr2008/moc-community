import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { SchedulePage } from "@/components/domain/event-site/schedule-page";
import { buildFestivalMetadata } from "@/lib/seo/metadata";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "site.sections" });
  return buildFestivalMetadata(locale, slug, { path: "schedule", title: t("schedule") });
}

export default async function EventSchedulePage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <SchedulePage slug={slug} />;
}
