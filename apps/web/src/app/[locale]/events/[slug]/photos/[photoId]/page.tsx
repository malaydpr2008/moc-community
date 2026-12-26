import type { Metadata } from "next";

import { SharedCard } from "@/components/domain/coverage/shared-card";
import { eventBelow } from "@/lib/site/event-below";
import { linkMetadata, loadLink } from "@/lib/site/event-link";

type Props = { params: Promise<{ locale: string; slug: string; photoId: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug, photoId } = await params;
  return linkMetadata(locale, slug, "photos", photoId);
}

/** One photo of a participant, as it opens from a message. */
export default async function EventPhotoPage({ params }: Props) {
  const { slug, photoId } = await params;
  const [first, below] = await Promise.all([loadLink(slug, "photos", photoId), eventBelow(slug)]);
  return <SharedCard key={photoId} slug={slug} kind="photos" id={photoId} first={first} below={below} />;
}
