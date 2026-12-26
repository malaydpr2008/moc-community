import type { MatchScorecard } from "@moc-community/api-client";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { cache } from "react";

import { MatchRead } from "@/components/domain/events/match-read";
import { previewOf, sideOf } from "@/lib/events/match-words";
import { buildPageMetadata } from "@/lib/seo/metadata";
import { eventBelow } from "@/lib/site/event-below";
import { fetchPublicJson } from "@/lib/site/server";

type Props = { params: Promise<{ locale: string; slug: string; matchId: string }> };

/** Always the newest: the preview of a link that somebody sends after the match must have the result. */
const load = cache((matchId: string) => fetchPublicJson<MatchScorecard>(`/api/v1/matches/${encodeURIComponent(matchId)}/scorecard/`, 0));

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { locale, slug, matchId } = await params;
  const path = `/events/${slug}/matches/${matchId}`;
  const [data, say] = await Promise.all([load(matchId), getTranslations({ locale })]);
  if (!data) return buildPageMetadata({ locale, path, title: locale === "hi" ? "मैच" : "Match" });
  return buildPageMetadata({
    locale,
    path,
    title: `${sideOf(data, "A", locale, say)} vs ${sideOf(data, "B", locale, say)}`,
    description: previewOf(data, locale, say),
  });
}

export default async function MatchPage({ params }: Props) {
  const { slug, matchId } = await params;
  const [first, below] = await Promise.all([load(matchId), eventBelow(slug)]);
  return <MatchRead key={matchId} slug={slug} matchId={matchId} first={first} below={below} />;
}
