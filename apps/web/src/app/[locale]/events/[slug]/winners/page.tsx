import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import type { CategoryWinners, EventAwardsPage } from "@moc-community/api-client";

import { EventWinners } from "@/components/domain/events/event-winners";
import { ChannelLine } from "@/components/domain/site/whatsapp";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export const revalidate = 30;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "site.sections" });
  return buildFestivalMetadata(locale, slug, { path: "winners", title: t("winners") });
}

export default async function EventWinnersPage({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { slug } = await params;
  const [winners, awards] = await Promise.all([
    fetchPublicJson<CategoryWinners[]>(`/api/v1/festivals/${encodeURIComponent(slug)}/winners/`, 30),
    fetchPublicJson<EventAwardsPage>(`/api/v1/festivals/${encodeURIComponent(slug)}/awards/`, 30),
  ]);
  return (
    <div className="space-y-6">
      <EventWinners slug={slug} first={winners} awards={awards?.awards ?? []} />
      <ChannelLine text="results" />
    </div>
  );
}
