import type { FestivalSections } from "@moc-community/api-client";

import { redirect } from "@/i18n/routing";
import { fetchPublicJson } from "@/lib/site/server";

/** Spec 022 FR-008: legacy /schedule redirects to /info if filled, else the event page. */
export default async function EventScheduleRedirect({
  params,
}: {
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  const sections = await fetchPublicJson<FestivalSections>(
    `/api/v1/festivals/${encodeURIComponent(slug)}/sections/`,
    30,
  );
  redirect({ href: sections?.info ? `/events/${slug}/info` : `/events/${slug}`, locale });
}
