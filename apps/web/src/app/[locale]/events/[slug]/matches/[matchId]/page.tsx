import type { Metadata } from "next";

import { MatchRead } from "@/components/domain/events/match-read";
import { buildCardMetadata } from "@/lib/seo/metadata";
import { eventBelow } from "@/lib/site/event-below";
import { loadMatch } from "@/lib/site/share-card";

type Props = { params: Promise<{ locale: string; slug: string; matchId: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug, matchId } = await params;
  return buildCardMetadata(locale, slug, "matches", matchId, locale === "hi" ? "मैच" : "Match");
}

export default async function MatchPage({ params }: Props) {
  const { slug, matchId } = await params;
  const [first, below] = await Promise.all([loadMatch(matchId), eventBelow(slug)]);
  return <MatchRead key={matchId} slug={slug} matchId={matchId} first={first} below={below} />;
}
