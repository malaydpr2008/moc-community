import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ScheduleView } from "@/components/domain/event-site/event-sections";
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
  return <ScheduleView slug={slug} />;
}
