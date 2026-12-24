import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ChooseParticipant } from "@/components/domain/photos/choose-participant";
import { buildFestivalMetadata } from "@/lib/seo/metadata";

export async function generateMetadata({ params }: { params: Promise<{ locale: string; slug: string }> }): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "photos" });
  return buildFestivalMetadata(locale, slug, { path: "photos", title: t("title") });
}

/** The address of the QR code of the event. */
export default async function EventPhotosPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <ChooseParticipant slug={slug} />;
}
