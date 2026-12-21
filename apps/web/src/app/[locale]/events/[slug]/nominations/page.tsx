import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { TalentNominationForm } from "@/components/domain/events/talent-nomination-form";
import { buildFestivalMetadata } from "@/lib/seo/metadata";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "talentNominations" });
  return buildFestivalMetadata(locale, slug, {
    path: "nominations",
    title: t("pageTitle"),
  });
}

export default async function EventNominationsPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <TalentNominationForm festivalSlug={slug} />;
}
