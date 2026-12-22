import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { FestivalList, HomePayload } from "@moc-community/api-client";

import { Link } from "@/i18n/routing";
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
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-heading text-[26px] font-extrabold leading-tight tracking-tight lg:text-[34px]">{t("title")}</h1>
          <p className="mt-1 text-base text-muted-foreground">{t("subtitle")}</p>
        </div>
        {/* Spec 011 Part C: winners of all events. */}
        <Link
          href="/winners"
          className="inline-flex min-h-12 items-center gap-2 text-base font-semibold text-primary underline underline-offset-4"
        >
          {t("allWinners")}
        </Link>
      </div>

      {all.length === 0 && (
        <div className="rounded-xl bg-secondary p-5">
          <p className="font-semibold">{t("emptyTitle")}</p>
          <p className="mt-1 text-base text-muted-foreground">{t("emptySubtitle")}</p>
        </div>
      )}

      <EventsIndexClient events={all} liveCounts={home?.live_counts ?? []} />
    </div>
  );
}
