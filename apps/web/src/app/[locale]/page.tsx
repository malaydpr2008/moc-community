import type { Metadata } from "next";
import { ArrowRight, BarChart3, CalendarDays, GitBranch, ListOrdered, Medal } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { FestivalSections, HomePayload } from "@moc-community/api-client";

import { InstallPwaBanner } from "@/components/domain/install-pwa-banner";
import { ShareButton } from "@/components/domain/ShareButton";
import {
  EventCard,
  EventMeta,
  EventStateBadge,
  RankingsMini,
  SectionTitle,
  WinnersGrid,
} from "@/components/domain/site/event-bits";
import { AdminStartHint, MemberQuickButtons } from "@/components/domain/site/home-client-bits";
import { Link } from "@/i18n/routing";
import { buildPageMetadata, getBrand } from "@/lib/seo/metadata";
import { fetchPublicJson, getSite } from "@/lib/site/server";
import { mediaPath, siteAbout, siteName, siteTagline } from "@/lib/site/shared";
import { pickField } from "@/lib/pick";

export const revalidate = 30;

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const brand = await getBrand(locale);
  return buildPageMetadata({ locale, path: "/", title: brand.siteName, isHome: true });
}

const SECTION_LINKS: { key: keyof FestivalSections; path: string; icon: typeof CalendarDays }[] = [
  { key: "schedule", path: "schedule", icon: CalendarDays },
  { key: "draws", path: "draws", icon: GitBranch },
  { key: "results", path: "results", icon: ListOrdered },
  { key: "winners", path: "winners", icon: Medal },
];

const QUICK =
  "inline-flex min-h-11 items-center gap-2 rounded-full border border-border bg-card px-4 text-sm font-semibold hover:border-orange-300 hover:text-primary";

export default async function HomePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("site.home");
  const tSection = await getTranslations("site.sections");
  const [site, home] = await Promise.all([
    getSite(),
    fetchPublicJson<HomePayload>("/api/v1/home/", 30),
  ]);

  const current = home?.current.festival ?? null;
  const sections = home?.current.sections ?? null;
  const live = home?.current.live ?? null;
  const upcoming = (home?.upcoming ?? []).filter((f) => f.id !== current?.id);
  const finished = (home?.finished ?? []).filter((f) => f.id !== current?.id);
  const winners = home?.latest_winners ?? [];
  const rankings = home?.rankings ?? [];
  const hasEvents = Boolean(current || upcoming.length || finished.length || home?.live_now.length);
  const name = siteName(site, locale);
  const aboutLine = siteTagline(site, locale) || siteAbout(site, locale);
  const cover = current ? mediaPath(current.cover_url) : site.coverUrl;
  const currentTitle = pickField(locale, current, "title");
  const currentDescription = pickField(locale, current, "description");
  const currentVenue = pickField(locale, current, "venue");
  const liveCount = (live?.matches_live ?? 0) + (live?.performances_live ?? 0);

  return (
    <div className="space-y-8">
      {/* 1. The current event, or the samaj's cover */}
      <section
        className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-orange-700 via-orange-600 to-amber-500 text-white shadow-sm"
        aria-labelledby="home-hero-title"
      >
        {cover && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={cover}
            alt=""
            className="absolute inset-0 h-full w-full object-cover"
            fetchPriority="high"
          />
        )}
        <div className={cover ? "relative bg-gradient-to-t from-black/80 via-black/50 to-black/20" : "relative"}>
          <div className="p-6 sm:p-8 lg:p-10">
            {current ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <EventStateBadge festival={current} className="bg-white/90 text-orange-800" />
                  {liveCount > 0 && (
                    <span className="rounded-full bg-red-600 px-2.5 py-0.5 text-xs font-bold">
                      {t("liveCount", { count: liveCount })}
                    </span>
                  )}
                </div>
                <h1 id="home-hero-title" className="mt-3 font-heading text-2xl font-extrabold leading-tight sm:text-4xl">
                  {currentTitle}
                </h1>
                <EventMeta festival={current} className="mt-2 text-white/90" />
                {currentDescription && (
                  <p className="mt-3 line-clamp-3 max-w-2xl text-sm text-white/90 sm:text-base">
                    {currentDescription}
                  </p>
                )}
                <div className="mt-5 flex flex-wrap items-center gap-3">
                  <Link
                    href={`/events/${current.slug}`}
                    className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-white px-5 text-sm font-bold text-orange-700 hover:bg-orange-50"
                  >
                    {t("openEvent")}
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                  <ShareButton
                    title={currentTitle}
                    text={currentDescription || currentVenue || undefined}
                    path={`/events/${current.slug}`}
                    className="[&_button]:border-white/40 [&_button]:bg-black/20 [&_button]:text-white [&_button]:hover:bg-black/30"
                  />
                </div>
              </>
            ) : (
              <>
                <h1 id="home-hero-title" className="font-heading text-2xl font-extrabold leading-tight sm:text-4xl">
                  {name}
                </h1>
                {aboutLine && (
                  <p className="mt-3 line-clamp-3 max-w-2xl text-sm text-white/90 sm:text-base">{aboutLine}</p>
                )}
                <div className="mt-5 flex flex-wrap gap-3">
                  <Link
                    href="/events"
                    className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-white px-5 text-sm font-bold text-orange-700 hover:bg-orange-50"
                  >
                    {t("allEvents")}
                  </Link>
                  <Link
                    href="/about"
                    className="inline-flex min-h-11 items-center rounded-lg border border-white/40 bg-black/20 px-5 text-sm font-bold text-white hover:bg-black/30"
                  >
                    {t("aboutUs")}
                  </Link>
                </div>
              </>
            )}
          </div>
        </div>
      </section>

      <AdminStartHint hasEvents={hasEvents} />

      {/* 2. Quick buttons */}
      <nav aria-label={t("quickButtons")} className="flex flex-wrap gap-2 empty:hidden">
        {current &&
          sections &&
          SECTION_LINKS.filter((s) => sections[s.key]).map(({ key, path, icon: Icon }) => (
            <Link key={key} href={`/events/${current.slug}/${path}`} className={QUICK}>
              <Icon className="h-4 w-4" />
              {tSection(key)}
            </Link>
          ))}
        <MemberQuickButtons />
      </nav>

      {/* 4. Latest winners */}
      {winners.length > 0 && (
        <section>
          <SectionTitle>{t("latestWinners")}</SectionTitle>
          <WinnersGrid winners={winners} showEvent />
        </section>
      )}

      {/* 6. Upcoming and past events */}
      {(upcoming.length > 0 || finished.length > 0) && (
        <div className="grid gap-8 lg:grid-cols-2">
          {upcoming.length > 0 && (
            <section>
              <SectionTitle
                action={
                  <Link href="/events" className="text-sm font-semibold text-primary hover:underline">
                    {t("allEvents")}
                  </Link>
                }
              >
                {t("upcoming")}
              </SectionTitle>
              <div className="grid gap-4 sm:grid-cols-2">
                {upcoming.map((f) => (
                  <EventCard key={f.id} festival={f} />
                ))}
              </div>
            </section>
          )}
          {finished.length > 0 && (
            <section>
              <SectionTitle
                action={
                  <Link href="/events" className="text-sm font-semibold text-primary hover:underline">
                    {t("allEvents")}
                  </Link>
                }
              >
                {t("past")}
              </SectionTitle>
              <div className="grid gap-4 sm:grid-cols-2">
                {finished.map((f) => (
                  <EventCard key={f.id} festival={f} />
                ))}
              </div>
            </section>
          )}
        </div>
      )}

      {/* 7. Stats & rankings */}
      {rankings.length > 0 && (
        <section>
          <SectionTitle
            action={
              <Link href="/stats" className="inline-flex items-center gap-1.5 text-sm font-semibold text-primary hover:underline">
                <BarChart3 className="h-4 w-4" />
                {t("allRankings")}
              </Link>
            }
          >
            {t("rankings")}
          </SectionTitle>
          <RankingsMini games={rankings} />
        </section>
      )}

      <InstallPwaBanner />
    </div>
  );
}
