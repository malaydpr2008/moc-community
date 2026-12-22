import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { VolunteerPage } from "@/components/domain/volunteers/volunteer-page";
import { buildFestivalMetadata } from "@/lib/seo/metadata";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "volunteer" });
  return buildFestivalMetadata(locale, slug, { path: "volunteer", title: t("title") });
}

export default async function EventVolunteerPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <VolunteerPage slug={slug} />;
}
