import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { FestivalList, HomePayload } from "@moc-community/api-client";

import { buildPageMetadata } from "@/lib/seo/metadata";
import { fetchPublicJson } from "@/lib/site/server";
import { EventsIndexClient } from "./EventsIndexClient";

export const revalidate = 30;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "site.eventsIndex" });
  return buildPageMetadata({
    locale,
    path: "/events",
    title: t("title"),
    description: t("subtitle"),
  });
}

/** Live now (current first), upcoming, finished by year — spec 015 FR-003; search and filters — spec 019 US8. */
export default async function EventsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("site.eventsIndex");
  const all = ((await fetchPublicJson<FestivalList[]>("/api/v1/festivals/", 30)) ?? []).filter(
    (f) => f.is_published !== false && !f.is_casual_bucket,
  );

  const home = await fetchPublicJson<HomePayload>("/api/v1/home/", 15);

  return (
    <div className="space-y-8">
      <div>
        <h1 className="font-heading text-2xl font-extrabold tracking-tight sm:text-3xl">{t("title")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("subtitle")}</p>
      </div>

      {all.length === 0 && (
        <div className="rounded-xl border border-dashed border-border bg-card p-8 text-center">
          <p className="font-semibold">{t("emptyTitle")}</p>
          <p className="mt-1 text-sm text-muted-foreground">{t("emptySubtitle")}</p>
        </div>
      )}

      <EventsIndexClient events={all} liveCounts={home?.live_counts ?? []} />
    </div>
  );
}
