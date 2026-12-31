import type { FestivalList } from "@moc-community/api-client";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ChooseParticipant } from "@/components/domain/photos/choose-participant";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export async function generateMetadata({ params }: { params: Promise<{ locale: string; slug: string }> }): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "photos" });
  return buildFestivalMetadata(locale, slug, { path: "photos", title: t("title") });
}

/** The address of the QR code of the event. */
export default async function EventPhotosPage({
  params,
  searchParams,
}: {
  params: Promise<{ slug: string }>;
  searchParams: Promise<{ programme?: string | string[] }>;
}) {
  const [{ slug }, { programme }] = await Promise.all([params, searchParams]);
  // The server cannot read a test event: then nothing is shared.
  const event = await fetchPublicJson<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, 30);
  return (
    <ChooseParticipant
      slug={slug}
      eventId={event?.id ?? ""}
      shares={event !== null && event.is_published !== false}
      first={typeof programme === "string" ? programme : ""}
    />
  );
}
