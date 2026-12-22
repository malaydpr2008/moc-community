import type { Metadata } from "next";

import { PersonPage } from "@/components/domain/event-site/person-page";

// A page about one person is for those who have the link, not for search engines.
export const metadata: Metadata = { robots: { index: false, follow: false } };

export default async function EventPersonPage({ params }: { params: Promise<{ slug: string; number: string }> }) {
  const { slug, number } = await params;
  return <PersonPage slug={slug} number={decodeURIComponent(number)} />;
}
