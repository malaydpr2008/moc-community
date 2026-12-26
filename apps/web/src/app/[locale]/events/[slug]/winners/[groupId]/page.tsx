import type { Metadata } from "next";

import { SharedCard } from "@/components/domain/coverage/shared-card";
import { eventBelow } from "@/lib/site/event-below";
import { linkMetadata, loadLink } from "@/lib/site/event-link";

type Props = { params: Promise<{ locale: string; slug: string; groupId: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug, groupId } = await params;
  return linkMetadata(locale, slug, "winners", groupId);
}

/** The winners of one group, as they open from a message. */
export default async function GroupWinnersPage({ params }: Props) {
  const { slug, groupId } = await params;
  const [first, below] = await Promise.all([loadLink(slug, "winners", groupId), eventBelow(slug)]);
  return <SharedCard key={groupId} slug={slug} kind="winners" id={groupId} first={first} below={below} />;
}
