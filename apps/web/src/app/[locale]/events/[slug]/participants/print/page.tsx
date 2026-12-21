import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ParticipantPrintView } from "@/components/domain/events/participant-print-view";
import { printMessages } from "@/i18n/print-messages";
import { buildFestivalMetadata } from "@/lib/seo/metadata";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "participantPrint" });
  return buildFestivalMetadata(locale, slug, {
    path: "participants/print",
    title: t("publicTitle"),
  });
}

export default async function PublicParticipantPrintPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <ParticipantPrintView festivalSlug={slug} mode="public" messages={printMessages} />;
}
