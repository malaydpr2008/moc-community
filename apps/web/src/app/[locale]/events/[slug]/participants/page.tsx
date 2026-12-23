import * as React from "react";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { ParticipantsPage } from "@/components/domain/event-site/participants-page";
import { EventFeedbackSection } from "@/components/domain/events/event-feedback-section";
import { buildFestivalMetadata } from "@/lib/seo/metadata";
import { LoadingBox } from "@/components/ui/loading-box";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}): Promise<Metadata> {
  const { locale, slug } = await params;
  const t = await getTranslations({ locale, namespace: "site.sections" });
  return buildFestivalMetadata(locale, slug, { path: "participants", title: t("participants") });
}

export default async function EventParticipantsPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return (
    <div className="space-y-10">
      <React.Suspense fallback={<LoadingBox className="h-96 rounded-xl bg-secondary" />}>
        <ParticipantsPage slug={slug} />
      </React.Suspense>
      <EventFeedbackSection festivalSlug={slug} />
    </div>
  );
}
