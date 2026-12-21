import { ArrowLeft } from "lucide-react";
import { getTranslations } from "next-intl/server";
import type { FestivalList, FestivalSections } from "@moc-community/api-client";

import { EventMenu } from "@/components/domain/event-site/event-menu";
import { LiveCricketBanner } from "@/components/domain/event-site/live-cricket-banner";
import { OfflineFestivalButton } from "@/components/domain/OfflineFestivalButton";
import { ShareButton } from "@/components/domain/ShareButton";
import { EventMeta, EventStateBadge } from "@/components/domain/site/event-bits";
import { Link } from "@/i18n/routing";
import { fetchPublicJson } from "@/lib/site/server";
import { mediaPath } from "@/lib/site/shared";
import { pickField } from "@/lib/pick";

/**
 * The event mini-site (spec 015 US2): the event's header and its own menu over every sub-page.
 * A draft is not public, so its pages render without this header and Organizers see it as before.
 */
export default async function EventLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string; slug: string }>;
}) {
  const { locale, slug } = await params;
  const t = await getTranslations("site.event");
  const path = `/api/v1/festivals/${encodeURIComponent(slug)}`;
  const [festival, sections] = await Promise.all([
    fetchPublicJson<FestivalList>(`${path}/`, 30),
    fetchPublicJson<FestivalSections>(`${path}/sections/`, 30),
  ]);

  if (!festival || festival.is_published === false) return <>{children}</>;

  const cover = mediaPath(festival.cover_url);
  const title = pickField(locale, festival, "title");
  const shareText =
    pickField(locale, festival, "description") || pickField(locale, festival, "venue") || undefined;

  return (
    <div className="space-y-5 print:space-y-0">
      <div className="space-y-5 print:hidden">
        <Link
          href="/events"
          className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-4 w-4" />
          {t("allEvents")}
        </Link>

        <header className="overflow-hidden rounded-2xl border border-border bg-card shadow-xs">
          {cover && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={cover} alt="" className="aspect-[16/5] w-full object-cover" fetchPriority="high" />
          )}
          <div className="flex flex-wrap items-start justify-between gap-4 p-5 sm:p-6">
            <div className="min-w-0">
              <EventStateBadge festival={festival} />
              <h1 className="mt-2 font-heading text-2xl font-extrabold leading-tight sm:text-3xl">
                {title}
              </h1>
              <EventMeta festival={festival} className="mt-2 text-muted-foreground" />
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <ShareButton
                title={title}
                text={shareText}
                path={`/events/${festival.slug}`}
              />
              <OfflineFestivalButton slug={festival.slug ?? slug} />
            </div>
          </div>
        </header>

        <LiveCricketBanner
          slug={festival.slug ?? slug}
          hasInnings={Boolean(sections?.has_innings)}
        />

        <EventMenu slug={festival.slug ?? slug} sections={sections} />
      </div>

      <div>{children}</div>
    </div>
  );
}
