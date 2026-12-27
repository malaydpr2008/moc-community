import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { PersonPage } from "@/components/domain/event-site/person-page";
import { buildCardMetadata } from "@/lib/seo/metadata";

type Props = { params: Promise<{ locale: string; slug: string; number: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug, number } = await params;
  const t = await getTranslations({ locale, namespace: "cards" });
  return buildCardMetadata(locale, slug, "people", decodeURIComponent(number), t("participant"));
}

export default async function EventPersonPage({ params }: Props) {
  const { slug, number } = await params;
  return <PersonPage slug={slug} number={decodeURIComponent(number)} />;
}
