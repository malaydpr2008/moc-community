import type { Metadata } from "next";
import type { FestivalList } from "@moc-community/api-client";
import { ArrowLeft } from "lucide-react";
import { getTranslations } from "next-intl/server";

import { EventFeedbackSection } from "@/components/domain/events/event-feedback-section";
import { ParticipantSheet } from "@/components/domain/events/participant-sheet";
import { Link } from "@/i18n/routing";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "site.sections" });
  return buildFestivalMetadata(locale, slug, { path: "participants", title: t("participants") });
}

export default async function EventParticipantsPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const [festival, tSections, tEvents] = await Promise.all([
    fetchPublicJson<FestivalList>(`/api/v1/festivals/${encodeURIComponent(slug)}/`, 30),
    getTranslations("site.sections"),
    getTranslations("events"),
  ]);
  // Draft/unpublished events hide EventLayout's header, so show a minimal heading & back link.
  const showFallbackHeader = !festival || festival.is_published === false;

  return (
    <div className="space-y-8">
      {showFallbackHeader && (
        <div className="space-y-2">
          <Link
            href={`/events/${slug}`}
            className="inline-flex min-h-12 items-center gap-1.5 text-base font-semibold text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            {tEvents("backToFestival")}
          </Link>
          <h1 className="font-heading text-3xl font-extrabold text-foreground">
            {tSections("participants")}
          </h1>
        </div>
      )}
      <ParticipantSheet festivalSlug={slug} showActivityFilter showCategoryFilter />
      <EventFeedbackSection festivalSlug={slug} />
    </div>
  );
}
