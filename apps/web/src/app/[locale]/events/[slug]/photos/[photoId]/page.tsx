import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { SharedCard } from "@/components/domain/coverage/shared-card";
import { buildCardMetadata } from "@/lib/seo/metadata";
import { eventBelow } from "@/lib/site/event-below";
import { loadLink } from "@/lib/site/share-card";

type Props = { params: Promise<{ locale: string; slug: string; photoId: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug, photoId } = await params;
  const t = await getTranslations({ locale, namespace: "photos" });
  return buildCardMetadata(locale, slug, "photos", photoId, t("title"));
}

/** One photo of a participant, as it opens from a message. */
export default async function EventPhotoPage({ params }: Props) {
  const { slug, photoId } = await params;
  const [first, below] = await Promise.all([loadLink(slug, "photos", photoId), eventBelow(slug)]);
  return <SharedCard key={photoId} slug={slug} kind="photos" id={photoId} first={first} below={below} />;
}
